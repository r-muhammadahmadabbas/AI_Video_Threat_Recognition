"""Compare live fall weights vs the new Kaggle candidate on URFD clips.

Prints, for each clip, how many sampled frames each model marks as fallen.
Fall clips should fire. ADL clips should stay quiet.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import cv2
from ultralytics import YOLO

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_URFD = ROOT / "data" / "urfd"
DEFAULT_OLD = ROOT / "backend" / "models" / "fall" / "best.pt"
DEFAULT_NEW = ROOT / "backend" / "models" / "fall" / "fall-yolo26n-v2-candidate.pt"

# Live 3-class head: fallen=0. New YOLO26n v2 head: fallen=0.
# Override with --old-fall-id / --new-fall-id if a checkpoint differs.


def sample_frames(video: Path, every: int) -> list:
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise SystemExit(f"cannot open {video}")
    frames = []
    index = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if index % every == 0:
            frames.append(frame)
        index += 1
    cap.release()
    return frames


def count_falls(model: YOLO, frames: list, fall_ids: set[int], conf: float, device: str) -> tuple[int, float]:
    hits = 0
    best = 0.0
    for frame in frames:
        result = model.predict(source=frame, conf=conf, device=device, verbose=False)[0]
        if result.boxes is None or len(result.boxes) == 0:
            continue
        classes = result.boxes.cls.tolist()
        scores = result.boxes.conf.tolist()
        frame_hit = False
        for cls, score in zip(classes, scores):
            if int(cls) in fall_ids:
                frame_hit = True
                best = max(best, float(score))
        if frame_hit:
            hits += 1
    return hits, best


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--urfd", type=Path, default=DEFAULT_URFD)
    parser.add_argument("--old", type=Path, default=DEFAULT_OLD)
    parser.add_argument("--new", type=Path, default=DEFAULT_NEW)
    parser.add_argument("--conf", type=float, default=0.40)
    parser.add_argument("--every", type=int, default=10)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--old-fall-id", type=int, default=0)
    parser.add_argument("--new-fall-id", type=int, default=0)
    parser.add_argument(
        "--clips",
        nargs="*",
        default=[
            "fall-01-cam0.mp4",
            "fall-05-cam0.mp4",
            "fall-10-cam0.mp4",
            "fall-15-cam0.mp4",
            "adl-01-cam0.mp4",
            "adl-05-cam0.mp4",
            "adl-10-cam0.mp4",
            "adl-15-cam0.mp4",
        ],
    )
    args = parser.parse_args()
    old_fall_ids = {args.old_fall_id}
    new_fall_ids = {args.new_fall_id}

    for path in (args.old, args.new):
        if not path.exists():
            raise SystemExit(f"missing weights: {path}")

    print(f"old: {args.old}")
    print(f"new: {args.new}")
    print(f"conf={args.conf} every={args.every} device={args.device}")
    print(f"old_fall_id={args.old_fall_id} new_fall_id={args.new_fall_id}")
    print()

    old_model = YOLO(str(args.old))
    new_model = YOLO(str(args.new))
    print("old classes:", old_model.names)
    print("new classes:", new_model.names)
    print()
    print(f"{'clip':22s} {'frames':>6s} {'old_hits':>8s} {'old_best':>8s} {'new_hits':>8s} {'new_best':>8s}")

    fall_old = fall_new = adl_old = adl_new = 0
    fall_clips = adl_clips = 0

    for name in args.clips:
        video = args.urfd / name
        if not video.exists():
            print(f"{name:22s} MISSING")
            continue
        frames = sample_frames(video, args.every)
        old_hits, old_best = count_falls(old_model, frames, old_fall_ids, args.conf, args.device)
        new_hits, new_best = count_falls(new_model, frames, new_fall_ids, args.conf, args.device)
        print(
            f"{name:22s} {len(frames):6d} {old_hits:8d} {old_best:8.3f} {new_hits:8d} {new_best:8.3f}"
        )
        if name.startswith("fall-"):
            fall_clips += 1
            if old_hits > 0:
                fall_old += 1
            if new_hits > 0:
                fall_new += 1
        else:
            adl_clips += 1
            if old_hits > 0:
                adl_old += 1
            if new_hits > 0:
                adl_new += 1

    print()
    print("=== summary (clip-level) ===")
    print(f"falls caught     old {fall_old}/{fall_clips}   new {fall_new}/{fall_clips}")
    print(f"ADL false alarms old {adl_old}/{adl_clips}   new {adl_new}/{adl_clips}")
    print()
    if fall_new > fall_old and adl_new <= adl_old:
        print("VERDICT: candidate looks better on these clips.")
    elif fall_new < fall_old or adl_new > adl_old:
        print("VERDICT: candidate is NOT clearly better. Do not replace live weights. Do not retrain yet.")
    else:
        print("VERDICT: mixed / similar. Keep live weights. Do not retrain yet.")


if __name__ == "__main__":
    main()
