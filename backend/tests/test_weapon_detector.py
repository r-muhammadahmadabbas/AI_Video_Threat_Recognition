"""Tests for weapon-detector confidence floors and temporal confirmation."""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np

from workers.cv_worker import weapon_detector


class FakeBox:
    def __init__(self, class_id, confidence, bbox):
        self.cls = np.array([class_id])
        self.conf = np.array([confidence])
        self.xyxy = np.array([bbox], dtype=float)


class FakeYOLO:
    def __init__(self, boxes):
        self._boxes = list(boxes)
        self.calls = 0
        self.last_source = None
        self.last_kwargs = {}
        self.names = {
            0: "firearm",
            1: "melee_weapon",
            2: "smartphone",
            3: "purse",
            4: "bill",
            5: "card",
        }

    def predict(self, source, **kwargs):
        self.calls += 1
        self.last_source = source
        self.last_kwargs = kwargs
        return [SimpleNamespace(boxes=self._boxes)]


def build_detector(monkeypatch, boxes, **kwargs):
    monkeypatch.setattr(weapon_detector, "YOLO", lambda _path: FakeYOLO(boxes))
    return weapon_detector.WeaponDetector(model_path="fake.pt", **kwargs)


def frame():
    return np.zeros((32, 32, 3), dtype=np.uint8)


class TestClassThresholds:
    def test_floor_rejects_detections_below_class_threshold(self, monkeypatch):
        detector = build_detector(
            monkeypatch,
            [FakeBox(0, 0.30, [11, 0, 21, 10])],
            class_thresholds={"firearm": 0.35},
        )

        assert detector.detect(frame()) == []

    def test_detection_above_floor_is_kept(self, monkeypatch):
        detector = build_detector(
            monkeypatch,
            [FakeBox(0, 0.40, [11, 0, 21, 10])],
            class_thresholds={"firearm": 0.35},
        )

        detections = detector.detect(frame())

        assert [d.class_name for d in detections] == ["firearm"]

    def test_configured_confidence_raises_the_floor(self, monkeypatch):
        detector = build_detector(
            monkeypatch,
            [FakeBox(0, 0.40, [11, 0, 21, 10])],
            confidence=0.6,
            class_thresholds={"firearm": 0.35},
        )

        assert detector.detect(frame()) == []
        assert detector.threshold_for("firearm") == 0.6

    def test_default_thresholds_apply_per_class(self, monkeypatch):
        detector = build_detector(
            monkeypatch,
            [
                FakeBox(0, 0.54, [11, 0, 21, 10]),  # below firearm 0.55
                FakeBox(1, 0.51, [11, 12, 21, 22]),  # above melee 0.50
            ],
        )

        detections = detector.detect(frame())

        assert [d.class_name for d in detections] == ["melee_weapon"]

    def test_non_threat_classes_pass_through_for_analyzer_to_filter(
        self, monkeypatch
    ):
        detector = build_detector(
            monkeypatch,
            [FakeBox(2, 0.46, [11, 0, 21, 10])],
        )

        detections = detector.detect(frame())

        assert [d.class_name for d in detections] == ["smartphone"]
        assert all(not d.is_threat for d in detections)

    def test_flip_pass_runs_at_lowest_effective_threshold(self, monkeypatch):
        detector = build_detector(
            monkeypatch,
            [],
            confidence=0.25,
            class_thresholds={"firearm": 0.5, "melee_weapon": 0.35},
        )

        detector.detect(frame())

        assert detector._run_confidence == 0.35

    def test_near_duplicate_same_class_boxes_collapse_to_one(self):
        # Flip-TTA style twin: same class, nearby centers, modest IoU.
        dets = [
            weapon_detector.WeaponDetection(
                "firearm", 0.78, (100.0, 100.0, 140.0, 130.0)
            ),
            weapon_detector.WeaponDetection(
                "firearm", 0.57, (108.0, 102.0, 148.0, 132.0)
            ),
        ]

        kept = weapon_detector.WeaponDetector._class_aware_nms(
            dets, iou_threshold=0.35
        )

        assert len(kept) == 1
        assert kept[0].confidence == 0.78
