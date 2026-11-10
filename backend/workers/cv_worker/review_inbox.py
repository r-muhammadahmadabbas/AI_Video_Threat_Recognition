"""Dump alert frames into a review inbox for hard-negative labeling.

Upload/live analysis writes one JPG + JSON per new rule event. A separate
keyboard tool moves items into ``negatives`` / ``positives`` so the next
fine-tune can treat confirmed FPs as background (or keep TPs).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import cv2
import numpy as np

DEFAULT_REVIEW_ROOT = (
    Path(__file__).resolve().parents[3] / "data" / "review"
)


def review_root(root: Path | None = None) -> Path:
    base = Path(root) if root is not None else DEFAULT_REVIEW_ROOT
    for name in ("inbox", "negatives", "positives", "skipped"):
        (base / name).mkdir(parents=True, exist_ok=True)
    return base


def _safe_stem(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", value.strip()) or "clip"
    return cleaned[:80]


def save_alert_frame(
    frame: np.ndarray,
    *,
    rule: str,
    timestamp: float,
    severity: str = "high",
    tracker_ids: list[int] | None = None,
    details: dict[str, Any] | None = None,
    source: str = "upload",
    root: Path | None = None,
) -> Path | None:
    """Write ``inbox/<source>_<ts>_<rule>_<n>.jpg`` + matching ``.json``.

    Returns the image path, or ``None`` if the frame could not be encoded.
    """
    if frame is None or getattr(frame, "size", 0) == 0:
        return None

    base = review_root(root)
    inbox = base / "inbox"
    stem = (
        f"{_safe_stem(source)}_{timestamp:.2f}_{_safe_stem(rule)}"
    )
    index = 0
    while True:
        image_path = inbox / f"{stem}_{index:02d}.jpg"
        if not image_path.exists():
            break
        index += 1

    ok = cv2.imwrite(str(image_path), frame)
    if not ok:
        return None

    payload = {
        "rule": rule,
        "timestamp": float(timestamp),
        "severity": severity,
        "tracker_ids": list(tracker_ids or []),
        "details": details or {},
        "source": source,
        "image": image_path.name,
    }
    image_path.with_suffix(".json").write_text(
        json.dumps(payload, indent=2),
        encoding="utf-8",
    )
    return image_path
