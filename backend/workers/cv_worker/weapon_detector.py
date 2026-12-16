"""Weapon detection using the fine-tuned YOLO26n model with temporal confirmation.

Detects firearms and melee weapons. Phone, purse, bill, and card are
lookalikes and do not raise an alert. The previous Weapons-130K YOLO26x
weights remain at models/model/best.pt and are not loaded.

Accuracy improvements:
- Temporal voting: weapon must appear in N consecutive frames
- Horizontal flip test-time augmentation
- Class-aware NMS to remove overlapping boxes
- Adaptive confidence per class
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

import cv2
from ultralytics import YOLO

if TYPE_CHECKING:
    from collections.abc import Mapping

    import numpy as np


# Legacy 6-class weapon-yolo26n index map (fallback if names missing).
WEAPON_CLASSES = {
    0: "firearm",
    1: "melee_weapon",
    2: "smartphone",
    3: "purse",
    4: "bill",
    5: "card",
}

# Normalize open-source YOLO labels (Gun/Knife/…) into product names.
CLASS_NAME_ALIASES = {
    "gun": "firearm",
    "guns": "firearm",
    "firearm": "firearm",
    "firearms": "firearm",
    "pistol": "firearm",
    "rifle": "firearm",
    "handgun": "firearm",
    "shotgun": "firearm",
    "knife": "melee_weapon",
    "knives": "melee_weapon",
    "melee": "melee_weapon",
    "melee_weapon": "melee_weapon",
    "smartphone": "smartphone",
    "phone": "smartphone",
    "purse": "purse",
    "bill": "bill",
    "card": "card",
}

THREAT_CLASSES = {"firearm", "melee_weapon"}

CLASS_CONFIDENCE = {
    # Raised to cut phone/remote/hand false guns on ADL / indoor clips.
    "firearm": 0.55,
    "melee_weapon": 0.50,
    "smartphone": 0.45,
    "purse": 0.45,
    "bill": 0.45,
    "card": 0.45,
}

DEFAULT_WEAPON_WEIGHTS = "weapon-opensource-yolov8n.pt"


@dataclass
class WeaponDetection:
    """A single weapon detection result."""

    class_name: str
    confidence: float
    bbox: tuple[float, float, float, float]
    is_threat: bool = field(init=False)

    def __post_init__(self) -> None:
        self.is_threat = self.class_name in THREAT_CLASSES


class WeaponDetector:
    """YOLO26n weapon detector with temporal confirmation.

    Uses multi-frame voting to reduce false positives: a weapon must be
    detected in at least `temporal_window` frames within the last
    `temporal_history` frames to be confirmed.
    """

    def __init__(
        self,
        model_path: str | None = None,
        confidence: float = 0.25,
        device: str = "cpu",
        *,
        temporal_window: int = 1,
        temporal_history: int = 6,
        class_thresholds: Mapping[str, float] | None = None,
    ) -> None:
        if model_path is None:
            model_path = str(
                Path(__file__).resolve().parents[2]
                / "models"
                / "model"
                / DEFAULT_WEAPON_WEIGHTS
            )
        self.model = YOLO(model_path)
        self.confidence = confidence
        self.device = device
        self.temporal_window = temporal_window
        self.temporal_history = temporal_history
        self._class_thresholds = dict(
            CLASS_CONFIDENCE if class_thresholds is None else class_thresholds
        )
        self._run_confidence = max(
            self.confidence, min(self._class_thresholds.values(), default=self.confidence)
        )
        self._history: deque[list[WeaponDetection]] = deque(maxlen=temporal_history)
        self._id_to_class = self._build_id_map(getattr(self.model, "names", None))

    def reset(self) -> None:
        """Drop temporal voting history so one instance can serve a new clip."""
        self._history.clear()

    @staticmethod
    def _build_id_map(names: object) -> dict[int, str]:
        """Map model class ids → product class names (firearm / melee_weapon / …)."""
        raw: dict[int, str] = {}
        if isinstance(names, dict):
            raw = {int(k): str(v) for k, v in names.items()}
        elif isinstance(names, (list, tuple)):
            raw = {i: str(v) for i, v in enumerate(names)}
        mapped: dict[int, str] = {}
        for cls_id, label in raw.items():
            product = CLASS_NAME_ALIASES.get(label.strip().lower())
            if product is not None:
                mapped[cls_id] = product
        # Fall back to legacy index map for any id the alias table missed.
        for cls_id, product in WEAPON_CLASSES.items():
            mapped.setdefault(cls_id, product)
        return mapped

    def _class_name_for(self, cls_id: int) -> str | None:
        return self._id_to_class.get(cls_id)

    def threshold_for(self, class_name: str) -> float:
        """Effective confidence floor for one class: config never lowers it."""
        return max(self.confidence, self._class_thresholds.get(class_name, self.confidence))

    def detect(self, frame: np.ndarray) -> list[WeaponDetection]:
        """Run weapon detection with flip augmentation and class-aware NMS."""
        results_normal = self.model.predict(
            source=frame,
            conf=self._run_confidence,
            device=self.device,
            verbose=False,
            iou=0.5,
        )

        frame_flipped = cv2.flip(frame, 1)
        results_flipped = self.model.predict(
            source=frame_flipped,
            conf=self._run_confidence,
            device=self.device,
            verbose=False,
            iou=0.5,
        )

        w = frame.shape[1]
        all_dets: list[WeaponDetection] = []

        for results, is_flip in [(results_normal, False), (results_flipped, True)]:
            for result in results:
                if result.boxes is None:
                    continue
                for box in result.boxes:
                    cls_id = int(box.cls[0])
                    conf = float(box.conf[0])
                    class_name = self._class_name_for(cls_id)
                    if class_name is None:
                        continue

                    x1, y1, x2, y2 = box.xyxy[0].tolist()
                    if is_flip:
                        x1, x2 = w - x2, w - x1

                    all_dets.append(
                        WeaponDetection(
                            class_name=class_name,
                            confidence=conf,
                            bbox=(x1, y1, x2, y2),
                        )
                    )

        all_dets = [
            detection
            for detection in all_dets
            if detection.confidence >= self.threshold_for(detection.class_name)
        ]

        # Flip-TTA often yields two slightly shifted boxes for one gun; a
        # strict 0.5 IoU keeps both. Merge more aggressively by overlap *or*
        # center proximity so the report is one weapon, not a twin pair.
        filtered = self._class_aware_nms(all_dets, iou_threshold=0.35)
        self._history.append(filtered)

        return self._temporal_vote(filtered)

    def _temporal_vote(
        self, current: list[WeaponDetection]
    ) -> list[WeaponDetection]:
        """Require temporal consistency to confirm detections."""
        if len(self._history) < self.temporal_window:
            return []

        confirmed: list[WeaponDetection] = []
        for det in current:
            if not det.is_threat:
                continue
            votes = 1
            for past in list(self._history)[:-1]:
                for pd in past:
                    if (
                        pd.class_name == det.class_name
                        and self._iou(pd.bbox, det.bbox) > 0.3
                    ):
                        votes += 1
                        break
            if votes >= self.temporal_window:
                confirmed.append(det)

        confirmed.extend([d for d in current if not d.is_threat])
        return confirmed

    @staticmethod
    def _class_aware_nms(
        detections: list[WeaponDetection], iou_threshold: float = 0.35
    ) -> list[WeaponDetection]:
        """Remove overlapping / near-duplicate detections of the same class."""
        by_class: dict[str, list[WeaponDetection]] = {}
        for d in detections:
            by_class.setdefault(d.class_name, []).append(d)

        kept: list[WeaponDetection] = []
        for dets in by_class.values():
            dets.sort(key=lambda d: d.confidence, reverse=True)
            remaining = dets
            while remaining:
                best = remaining.pop(0)
                kept.append(best)
                remaining = [
                    d
                    for d in remaining
                    if not WeaponDetector._same_object(best.bbox, d.bbox, iou_threshold)
                ]
        return kept

    @staticmethod
    def _same_object(
        a: tuple[float, float, float, float],
        b: tuple[float, float, float, float],
        iou_threshold: float,
    ) -> bool:
        if WeaponDetector._iou(a, b) >= iou_threshold:
            return True
        # Flip remapping can leave low IoU but nearly the same center.
        ax = (a[0] + a[2]) / 2.0
        ay = (a[1] + a[3]) / 2.0
        bx = (b[0] + b[2]) / 2.0
        by = (b[1] + b[3]) / 2.0
        dist = ((ax - bx) ** 2 + (ay - by) ** 2) ** 0.5
        diag = min(
            max(a[2] - a[0], a[3] - a[1], 1.0),
            max(b[2] - b[0], b[3] - b[1], 1.0),
        )
        return dist <= 0.45 * diag

    @staticmethod
    def _iou(a, b) -> float:
        ax1, ay1, ax2, ay2 = a
        bx1, by1, bx2, by2 = b
        ix1, iy1 = max(ax1, bx1), max(ay1, by1)
        ix2, iy2 = min(ax2, bx2), min(ay2, by2)
        iw, ih = max(0, ix2 - ix1), max(0, iy2 - iy1)
        inter = iw * ih
        area_a = (ax2 - ax1) * (ay2 - ay1)
        area_b = (bx2 - bx1) * (by2 - by1)
        union = area_a + area_b - inter
        return inter / union if union > 0 else 0.0
