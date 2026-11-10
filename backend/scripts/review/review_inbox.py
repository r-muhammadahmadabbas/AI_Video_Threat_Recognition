"""Keyboard review for alert frames dumped to data/review/inbox.

Keys
----
n  hard negative (false alarm) → negatives/  + empty YOLO label
y  true positive (keep alert)  → positives/
s  skip                        → skipped/
q  quit

Run from repo root or backend::

    python backend/scripts/review/review_inbox.py
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_REVIEW = ROOT / "data" / "review"
WINDOW_NAME = "review inbox (n/y/s/q)"

# Soft caps so 1080p/4K alert dumps still fit on a laptop screen.
DEFAULT_MAX_WIDTH = 1280
DEFAULT_MAX_HEIGHT = 720


def _load_meta(image_path: Path) -> dict:
    meta_path = image_path.with_suffix(".json")
    if not meta_path.is_file():
        return {"rule": "?", "timestamp": 0.0, "source": image_path.stem}
    return json.loads(meta_path.read_text(encoding="utf-8"))


def _move_pair(image_path: Path, dest_dir: Path) -> None:
    dest_dir.mkdir(parents=True, exist_ok=True)
    meta_path = image_path.with_suffix(".json")
    shutil.move(str(image_path), str(dest_dir / image_path.name))
    if meta_path.is_file():
        shutil.move(str(meta_path), str(dest_dir / meta_path.name))


def _write_empty_yolo_label(image_path: Path, negatives_dir: Path) -> None:
    """Background sample: empty label file next to the moved image."""
    (negatives_dir / f"{image_path.stem}.txt").write_text("", encoding="utf-8")


def _screen_caps() -> tuple[int, int]:
    """Prefer ~70% of the primary screen; fall back to laptop-safe defaults."""
    try:
        import tkinter as tk

        root = tk.Tk()
        root.withdraw()
        width = max(640, int(root.winfo_screenwidth() * 0.7))
        height = max(480, int(root.winfo_screenheight() * 0.7))
        root.destroy()
        return width, height
    except Exception:
        return DEFAULT_MAX_WIDTH, DEFAULT_MAX_HEIGHT


def _fit_display(
    frame: np.ndarray,
    *,
    max_width: int,
    max_height: int,
) -> tuple[np.ndarray, float]:
    """Downscale for on-screen review only; originals on disk stay untouched."""
    height, width = frame.shape[:2]
    scale = min(max_width / max(width, 1), max_height / max(height, 1), 1.0)
    if scale >= 0.999:
        return frame, 1.0
    resized = cv2.resize(
        frame,
        (max(1, int(width * scale)), max(1, int(height * scale))),
        interpolation=cv2.INTER_AREA,
    )
    return resized, scale


def _annotate(
    frame: np.ndarray,
    meta: dict,
    *,
    scale: float,
) -> np.ndarray:
    display = frame.copy()
    label = (
        f"{meta.get('rule', '?')}  t={meta.get('timestamp', '?')}  "
        f"{meta.get('source', '')}   [n=FP  y=real  s=skip  q=quit]"
    )
    font_scale = 0.55 if display.shape[1] < 900 else 0.7
    thickness = 1 if display.shape[1] < 900 else 2
    cv2.rectangle(
        display,
        (0, 0),
        (display.shape[1], 36),
        (0, 0, 0),
        thickness=-1,
    )
    cv2.putText(
        display,
        label,
        (10, 24),
        cv2.FONT_HERSHEY_SIMPLEX,
        font_scale,
        (0, 255, 255),
        thickness,
        lineType=cv2.LINE_AA,
    )
    details = meta.get("details") or {}
    bbox = details.get("bbox")
    if isinstance(bbox, (list, tuple)) and len(bbox) >= 4:
        x1, y1, x2, y2 = (int(float(v) * scale) for v in bbox[:4])
        cv2.rectangle(display, (x1, y1), (x2, y2), (0, 165, 255), 2)
    return display


def review(inbox: Path, *, max_width: int, max_height: int) -> int:
    images = sorted(inbox.glob("*.jpg"))
    if not images:
        print(f"No frames in {inbox}")
        return 0

    print(f"{len(images)} frame(s) in inbox")
    print(f"display cap {max_width}x{max_height} (source files unchanged)")
    print("keys: n=hard-neg  y=true-positive  s=skip  q=quit")

    cv2.namedWindow(WINDOW_NAME, cv2.WINDOW_NORMAL)

    reviewed = 0
    for image_path in images:
        if not image_path.is_file():
            continue
        meta = _load_meta(image_path)
        frame = cv2.imread(str(image_path))
        if frame is None:
            print(f"skip unreadable {image_path.name}")
            continue

        fitted, scale = _fit_display(
            frame, max_width=max_width, max_height=max_height
        )
        display = _annotate(fitted, meta, scale=scale)
        height, width = display.shape[:2]
        cv2.resizeWindow(WINDOW_NAME, width, height)
        cv2.imshow(WINDOW_NAME, display)

        while True:
            key = cv2.waitKey(0) & 0xFF
            if key in (ord("q"), 27):
                cv2.destroyAllWindows()
                print(f"reviewed {reviewed}, quit")
                return reviewed
            if key == ord("n"):
                dest = inbox.parent / "negatives"
                _move_pair(image_path, dest)
                _write_empty_yolo_label(image_path, dest)
                print(f"NEG  {image_path.name}")
                reviewed += 1
                break
            if key == ord("y"):
                _move_pair(image_path, inbox.parent / "positives")
                print(f"POS  {image_path.name}")
                reviewed += 1
                break
            if key == ord("s"):
                _move_pair(image_path, inbox.parent / "skipped")
                print(f"SKIP {image_path.name}")
                reviewed += 1
                break

    cv2.destroyAllWindows()
    print(f"done, reviewed {reviewed}")
    return reviewed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=DEFAULT_REVIEW,
        help="Review root containing inbox/ negatives/ positives/",
    )
    screen_w, screen_h = _screen_caps()
    parser.add_argument(
        "--max-width",
        type=int,
        default=screen_w,
        help=f"Max review window width (default: {screen_w})",
    )
    parser.add_argument(
        "--max-height",
        type=int,
        default=screen_h,
        help=f"Max review window height (default: {screen_h})",
    )
    args = parser.parse_args(argv)
    inbox = args.root / "inbox"
    inbox.mkdir(parents=True, exist_ok=True)
    return 0 if review(
        inbox, max_width=args.max_width, max_height=args.max_height
    ) >= 0 else 1


if __name__ == "__main__":
    sys.exit(main())
