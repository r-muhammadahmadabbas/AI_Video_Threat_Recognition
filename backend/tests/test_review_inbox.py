"""Tests for alert-frame review inbox dumps."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from workers.cv_worker.review_inbox import review_root, save_alert_frame


def test_save_alert_frame_writes_image_and_json(tmp_path: Path):
    frame = np.zeros((48, 64, 3), dtype=np.uint8)
    frame[:] = (40, 80, 120)

    image_path = save_alert_frame(
        frame,
        rule="person_down",
        timestamp=1.2,
        severity="high",
        tracker_ids=[7],
        details={"bbox": [1, 2, 3, 4]},
        source="dog_clip.mp4",
        root=tmp_path,
    )

    assert image_path is not None
    assert image_path.is_file()
    meta = image_path.with_suffix(".json")
    assert meta.is_file()
    text = meta.read_text(encoding="utf-8")
    assert "person_down" in text
    assert "dog_clip" in text
    assert (tmp_path / "inbox").is_dir()
    assert (tmp_path / "negatives").is_dir()


def test_review_root_creates_buckets(tmp_path: Path):
    root = review_root(tmp_path / "review")
    assert (root / "inbox").is_dir()
    assert (root / "positives").is_dir()
    assert (root / "skipped").is_dir()
