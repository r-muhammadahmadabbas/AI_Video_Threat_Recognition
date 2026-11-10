"""Video/image upload and threat detection API endpoints."""

from __future__ import annotations

import asyncio
import tempfile
import threading
from pathlib import Path

import cv2
import numpy as np
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.auth import get_current_active_user
from app.config import settings
from app.db.models import User
from app.logging import get_logger
from workers.cv_worker.pipeline import DetectionPipeline
from workers.cv_worker.review_inbox import save_alert_frame

logger = get_logger(__name__)
router = APIRouter()

#: Analyze every Nth source frame. Falls need temporal density: 1-in-25
#: sampling leaves ByteTrack unable to confirm a track while the person's box
#: changes shape mid-fall, while 1-in-5 keeps the tracker fed at roughly 6 Hz.
SAMPLE_EVERY = 5
#: Effective analysis rate for a 30 fps upload; the pipeline's model cadences
#: and ByteTrack's motion model are expressed in analyzed frames.
ANALYZED_FPS = 6.0
#: Match the Detect UI promise. Whole-file buffering still happens, so this
#: is a hard process guard rather than a streaming limit.
MAX_UPLOAD_BYTES = 500 * 1024 * 1024


async def _read_upload(upload: UploadFile, *, limit: int = MAX_UPLOAD_BYTES) -> bytes:
    content = await upload.read(limit + 1)
    if len(content) > limit:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Upload exceeds {limit // (1024 * 1024)} MB",
        )
    return content

_pipeline: DetectionPipeline | None = None
_pipeline_lock = threading.Lock()


def _get_pipeline() -> DetectionPipeline:
    """Lazily build a single shared pipeline (models load once per process)."""
    global _pipeline
    if _pipeline is None:
        with _pipeline_lock:
            if _pipeline is None:
                logger.info(
                    "Loading detection models",
                    weapon=settings.model.weapon_detection_enabled,
                    pose_fall=settings.model.pose_fall_detection_enabled,
                    violence=settings.model.violence_detection_enabled,
                )
                # Full threat stack for upload analysis (same product idea as
                # live CCTV): person + weapon + pose/fall + violence together.
                # Weapon FPs are controlled by confidence/temporal filters, not
                # by disabling the model.
                _pipeline = DetectionPipeline(
                    confidence=0.30,
                    frame_rate=ANALYZED_FPS,
                    weapon_enabled=True,
                    weapon_confidence=max(
                        0.55, settings.model.weapon_confidence
                    ),
                    weapon_model_path=settings.model.weapon_model_path,
                    violence_enabled=True,
                    violence_confidence=settings.model.violence_confidence,
                    violence_model_path=settings.model.violence_model_path,
                    pose_enabled=True,
                    fall_enabled=True,
                )
    return _pipeline


class DetectionResult(BaseModel):
    timestamp: float
    class_name: str
    confidence: float
    bbox: list[float]
    is_threat: bool
    track_id: int
    weapon: bool
    weapon_conf: float
    fall: bool = False
    violence: bool = False


class RuleEventResult(BaseModel):
    rule: str
    severity: str
    timestamp: float
    tracker_ids: list[int]
    details: dict


class DetectionResponse(BaseModel):
    total_frames: int
    detections: list[DetectionResult]
    events: list[RuleEventResult]


def _analyzed_fps(source_fps: float) -> float:
    """Rate of frames the upload pipeline actually feeds the tracker."""
    if source_fps <= 0:
        return ANALYZED_FPS
    return source_fps / SAMPLE_EVERY


def _dump_new_events(
    frame,
    *,
    timestamp: float,
    source: str,
    known: set[tuple[str, float, tuple[int, ...]]],
    pipeline: DetectionPipeline,
) -> list[RuleEventResult]:
    """Persist alert frames for hard-neg review; return newly seen events."""
    fresh: list[RuleEventResult] = []
    for event in pipeline.events:
        if event.timestamp != timestamp:
            continue
        key = (event.rule, event.timestamp, tuple(event.tracker_ids))
        if key in known:
            continue
        known.add(key)
        row = RuleEventResult(
            rule=event.rule,
            severity=event.severity,
            timestamp=event.timestamp,
            tracker_ids=event.tracker_ids,
            details=event.details,
        )
        fresh.append(row)
        try:
            save_alert_frame(
                frame,
                rule=event.rule,
                timestamp=event.timestamp,
                severity=event.severity,
                tracker_ids=event.tracker_ids,
                details=event.details,
                source=source,
            )
        except Exception:
            logger.exception(
                "review inbox dump failed",
                rule=event.rule,
                timestamp=event.timestamp,
            )
    return fresh


def _process_video_file(path: Path, *, source: str = "upload") -> DetectionResponse:
    cap = cv2.VideoCapture(str(path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    frame_idx = 0
    all_detections: list[DetectionResult] = []
    unique_events: list[RuleEventResult] = []
    known_events: set[tuple[str, float, tuple[int, ...]]] = set()

    with _get_pipeline().exclusive_session(frame_rate=_analyzed_fps(fps)) as pipeline:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if frame_idx % SAMPLE_EVERY == 0:
                ts = round(frame_idx / fps, 2)
                _, dets = pipeline.process_frame(frame, ts)

                for detection in dets:
                    all_detections.append(DetectionResult(**detection))

                unique_events.extend(
                    _dump_new_events(
                        frame,
                        timestamp=ts,
                        source=source,
                        known=known_events,
                        pipeline=pipeline,
                    )
                )
            frame_idx += 1
    cap.release()

    return DetectionResponse(
        total_frames=total_frames,
        detections=all_detections,
        events=unique_events,
    )


def _process_image_bytes(
    content: bytes, *, source: str = "upload"
) -> DetectionResponse:
    frame = cv2.imdecode(np.frombuffer(content, np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Could not decode image file",
        )

    with _get_pipeline().exclusive_session() as pipeline:
        _, dets = pipeline.process_frame(frame, 0.0)

        detections = [DetectionResult(**detection) for detection in dets]
        known_events: set[tuple[str, float, tuple[int, ...]]] = set()
        events = _dump_new_events(
            frame,
            timestamp=0.0,
            source=source,
            known=known_events,
            pipeline=pipeline,
        )

    return DetectionResponse(total_frames=1, detections=detections, events=events)


@router.get("/")
async def serve_index() -> FileResponse:
    index_path = Path(__file__).parent.parent / "static" / "index.html"
    return FileResponse(str(index_path))


@router.post("/api/detect", response_model=DetectionResponse)
async def detect_threats(
    video: UploadFile = File(...),
    current_user: User = Depends(get_current_active_user),
) -> DetectionResponse:
    logger.info(
        "Video received",
        filename=video.filename,
        user_id=current_user.id,
    )

    content = await _read_upload(video)
    with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tmp:
        tmp.write(content)
        tmp_path = Path(tmp.name)

    source = Path(video.filename or "upload").stem
    try:
        result = await asyncio.to_thread(
            _process_video_file, tmp_path, source=source
        )
        logger.info(
            "Done",
            detections=len(result.detections),
            events=len(result.events),
        )
        return result
    finally:
        import time

        for _ in range(5):
            try:
                tmp_path.unlink(missing_ok=True)
                break
            except PermissionError:
                time.sleep(0.5)


@router.post("/api/detect/image", response_model=DetectionResponse)
async def detect_image(
    image: UploadFile = File(...),
    current_user: User = Depends(get_current_active_user),
) -> DetectionResponse:
    logger.info(
        "Image received",
        filename=image.filename,
        user_id=current_user.id,
    )
    content = await _read_upload(image)
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Empty image upload",
        )
    source = Path(image.filename or "upload").stem
    return await asyncio.to_thread(
        _process_image_bytes, content, source=source
    )
