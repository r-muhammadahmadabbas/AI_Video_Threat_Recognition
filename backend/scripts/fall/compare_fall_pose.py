"""Step 1: compare live vs V2 fall weights with pose ON (person_down stack).

Uses the same DetectionPipeline / PersonDownRule path as the product:
person detect + fall model + pose posture + geometry/smoothing.

Counts person_down events per clip. Fall clips should fire; ADL should not.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parents[3]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

DEFAULT_URFD = ROOT / "data" / "urfd"
DEFAULT_OLD = ROOT / "backend" / "models" / "fall" / "best.pt"
DEFAULT_NEW = ROOT / "backend" / "models" / "fall" / "fall-yolo26n-v2-candidate.pt"
DEFAULT_CLIPS = [
    "fall-01-cam0.mp4",
    "fall-05-cam0.mp4",
    "fall-10-cam0.mp4",
    "fall-15-cam0.mp4",
    "adl-01-cam0.mp4",
    "adl-05-cam0.mp4",
    "adl-10-cam0.mp4",
    "adl-15-cam0.mp4",
]


def build_pipeline(fall_model: Path, *, fall_conf: float, device: str, target_fps: float):
    from workers.cv_worker.analyzer import AnalyzerConfig, FrameAnalyzer
    from workers.cv_worker.pipeline import DetectionPipeline

    analyzer = FrameAnalyzer(
        AnalyzerConfig(
            device=device,
            person_confidence=0.30,
            weapon_enabled=False,
            pose_enabled=True,
            pose_interval=1,
            fall_enabled=True,
            fall_model_path=str(fall_model),
            fall_confidence=fall_conf,
            fall_class_ids=(0,),
            violence_enabled=False,
        )
    )
    return DetectionPipeline(
        confidence=0.30,
        frame_rate=target_fps,
        analyzer=analyzer,
    )


def count_person_down(
    pipeline,
    video: Path,
    *,
    every: int,
    target_fps: float,
) -> tuple[int, int]:
    """Return (person_down_events, frames_processed)."""
    pipeline.reset_session()
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise SystemExit(f"cannot open {video}")

    frame_index = 0
    processed = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if frame_index % every == 0:
            timestamp = processed / max(target_fps, 1e-6)
            pipeline.process_frame(frame, timestamp)
            processed += 1
        frame_index += 1
    cap.release()

    down = sum(1 for event in pipeline.events if event.rule == "person_down")
    return down, processed


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--urfd", type=Path, default=DEFAULT_URFD)
    parser.add_argument("--old", type=Path, default=DEFAULT_OLD)
    parser.add_argument("--new", type=Path, default=DEFAULT_NEW)
    parser.add_argument("--fall-conf", type=float, default=0.40)
    parser.add_argument("--every", type=int, default=10)
    parser.add_argument("--target-fps", type=float, default=5.0)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--clips", nargs="*", default=DEFAULT_CLIPS)
    args = parser.parse_args()

    for path in (args.old, args.new):
        if not path.exists():
            raise SystemExit(f"missing weights: {path}")

    print("STEP 1 — URFD compare with pose ON (person_down)")
    print(f"old (live): {args.old}")
    print(f"new (v2):   {args.new}")
    print(
        f"fall_conf={args.fall_conf} every={args.every} "
        f"target_fps={args.target_fps} device={args.device}"
    )
    print()

    print("loading live pipeline…")
    old_pipe = build_pipeline(
        args.old, fall_conf=args.fall_conf, device=args.device, target_fps=args.target_fps
    )
    print("loading v2 pipeline…")
    new_pipe = build_pipeline(
        args.new, fall_conf=args.fall_conf, device=args.device, target_fps=args.target_fps
    )

    print()
    print(
        f"{'clip':22s} {'frames':>6s} {'old_pd':>8s} {'new_pd':>8s}"
    )

    fall_old = fall_new = adl_old = adl_new = 0
    fall_clips = adl_clips = 0

    for name in args.clips:
        video = args.urfd / name
        if not video.exists():
            print(f"{name:22s} MISSING")
            continue
        old_pd, frames = count_person_down(
            old_pipe, video, every=args.every, target_fps=args.target_fps
        )
        new_pd, _ = count_person_down(
            new_pipe, video, every=args.every, target_fps=args.target_fps
        )
        print(f"{name:22s} {frames:6d} {old_pd:8d} {new_pd:8d}")

        if name.startswith("fall-"):
            fall_clips += 1
            if old_pd > 0:
                fall_old += 1
            if new_pd > 0:
                fall_new += 1
        else:
            adl_clips += 1
            if old_pd > 0:
                adl_old += 1
            if new_pd > 0:
                adl_new += 1

    print()
    print("=== summary (clip-level person_down) ===")
    print(f"falls caught     old {fall_old}/{fall_clips}   new {fall_new}/{fall_clips}")
    print(f"ADL false alarms old {adl_old}/{adl_clips}   new {adl_new}/{adl_clips}")
    print()

    if fall_new >= fall_old and adl_new < adl_old:
        print("VERDICT: V2 better with pose on. Candidate can replace live.")
    elif fall_new > fall_old and adl_new <= adl_old:
        print("VERDICT: V2 better with pose on. Candidate can replace live.")
    elif fall_new < fall_old or adl_new > adl_old:
        print(
            "VERDICT: V2 is NOT clearly better with pose on. "
            "Keep live. Go to Step 2 (raise conf) or hard-negative fine-tune."
        )
    else:
        print(
            "VERDICT: mixed / similar with pose on. Keep live. "
            "Go to Step 2 (raise conf) before any retrain."
        )


if __name__ == "__main__":
    main()
