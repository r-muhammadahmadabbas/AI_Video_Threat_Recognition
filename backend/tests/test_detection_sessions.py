"""Phase-1 isolation and evidence-window timing."""

from __future__ import annotations

import threading

import numpy as np

from workers.cv_worker.main import CVWorker
from workers.cv_worker.pipeline import DetectionPipeline
from workers.cv_worker.rolling_buffer import BufferedFrame, RollingBuffer
from workers.cv_worker.rules.base import RuleTrigger
from workers.cv_worker.video_source import Frame
from tests.test_pipeline import FakeAnalyzer


def test_exclusive_sessions_do_not_interleave():
    pipeline = DetectionPipeline(analyzer=FakeAnalyzer())
    seen: list[str] = []

    def work(name: str) -> None:
        with pipeline.exclusive_session():
            seen.append(name)
            threading.Event().wait(0.05)
            seen.append(name)

    threads = [
        threading.Thread(target=work, args=("a",)),
        threading.Thread(target=work, args=("b",)),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert seen in (["a", "a", "b", "b"], ["b", "b", "a", "a"])


def test_evidence_window_uses_processed_frames_not_source_ids():
    worker = CVWorker("cam", "clip.mp4", camera_id=None, incident_sink=_Sink())
    worker._processed_frames = 10
    worker._rolling_buffer = RollingBuffer(capacity=4)
    blank = np.zeros((8, 8, 3), dtype=np.uint8)
    trigger = RuleTrigger(
        rule_id="weapon",
        rule_name="Weapon",
        zone_id="z",
        zone_name="Zone",
        tracker_id=1,
        timestamp=1.0,
        severity="high",
        confidence=0.9,
    )
    frame = Frame(
        data=blank,
        timestamp=100.0,
        frame_number=10_000,
        source_id="cam",
        media_time=3.0,
    )
    worker._open_window(trigger, incident_id=1, frame=frame)
    post = worker._post_event_frames()
    assert worker._active_windows[0].until_frame == 10 + post

    for step in range(post):
        processed = 11 + step
        worker._append_to_active_windows(
            BufferedFrame(
                frame_number=10_000 + step * 30,
                timestamp=0.0,
                data=blank,
            ),
            processed,
        )
        worker._close_windows(processed)
        assert worker._active_windows

    worker._close_windows(10 + post + 1)
    assert worker._active_windows == []


class _Sink:
    def record(self, _record):
        return 1
