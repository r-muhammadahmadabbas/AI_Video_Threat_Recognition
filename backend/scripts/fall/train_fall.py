"""Fine-tune YOLO26n on the merged fall dataset and run the three gates.

Gates
-----
G1  mAP50 on the subject-split validation set                >= 0.85
G2  mAP50 on the unseen Le2i room (cross-room generalisation) >= 0.65
G3  fall-class false-positive rate on empty-room images      <= 0.05

This script is written so a gate failure cannot wipe the checkpoint:
  1. best.pt is copied to --copy-to as soon as training ends
  2. each gate is wrapped so an exception still writes gates.json
  3. G3 never passes a Python list of paths to predict() — that OOMs on T4

Run on Kaggle after prepare_fall_dataset.py:

    python train_fall.py --data /kaggle/working/fall/data.yaml --device 0
"""

from __future__ import annotations

import argparse
import json
import shutil
import traceback
from pathlib import Path

from ultralytics import YOLO


IMAGE_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
FALL_CLASS_ID = 1  # names: 0=nofall, 1=fall


def evaluate_gate(name: str, value: float | None, threshold: float, higher_is_better: bool) -> dict:
    if value is None:
        return {
            "gate": name,
            "value": None,
            "threshold": threshold,
            "rule": ">=" if higher_is_better else "<=",
            "passed": False,
            "skipped": True,
        }
    passed = value >= threshold if higher_is_better else value <= threshold
    return {
        "gate": name,
        "value": round(float(value), 4),
        "threshold": threshold,
        "rule": ">=" if higher_is_better else "<=",
        "passed": bool(passed),
    }


def clear_cuda() -> None:
    try:
        import torch

        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass


def list_images(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.iterdir() if p.suffix.lower() in IMAGE_EXT)


def background_false_alarms(model: YOLO, background_dir: Path, conf: float, imgsz: int) -> tuple[int, int, int]:
    """Count empty-room images that fire a fall box.

    Returns (fall_alarms, any_box_alarms, n_images).

    Never pass a Python list of paths into predict(): Ultralytics stacks the
    whole list as one batch and OOMs on a T4. Folder + batch + stream is safe.
    One-image fallback exists if the folder call still fails.
    """
    images = list_images(background_dir)
    if not images:
        return 0, 0, 0

    fall_alarms = 0
    any_alarms = 0
    clear_cuda()

    try:
        results = model.predict(
            source=str(background_dir),
            conf=conf,
            imgsz=imgsz,
            batch=8,
            stream=True,
            verbose=False,
        )
        for result in results:
            if result.boxes is None or len(result.boxes) == 0:
                continue
            any_alarms += 1
            classes = result.boxes.cls.tolist()
            if any(int(c) == FALL_CLASS_ID for c in classes):
                fall_alarms += 1
        return fall_alarms, any_alarms, len(images)
    except Exception as exc:
        print(f"WARNING: folder predict failed ({exc}); falling back to one image at a time", flush=True)
        clear_cuda()

    fall_alarms = 0
    any_alarms = 0
    for path in images:
        try:
            result = model.predict(
                source=str(path),
                conf=conf,
                imgsz=imgsz,
                verbose=False,
            )[0]
        except Exception as exc:
            print(f"WARNING: skip {path.name}: {exc}", flush=True)
            clear_cuda()
            continue
        if result.boxes is None or len(result.boxes) == 0:
            continue
        any_alarms += 1
        classes = result.boxes.cls.tolist()
        if any(int(c) == FALL_CLASS_ID for c in classes):
            fall_alarms += 1
    return fall_alarms, any_alarms, len(images)


def write_report(path: Path, report: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", type=Path, default=Path("/kaggle/working/fall/data.yaml"))
    parser.add_argument("--model", default="yolo26n.pt")
    parser.add_argument("--epochs", type=int, default=100)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=32)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--device", default="0", help="0, 0,1, or cpu")
    parser.add_argument("--project", type=Path, default=Path("/kaggle/working/runs"))
    parser.add_argument("--name", default="fall26n")
    parser.add_argument("--patience", type=int, default=20)
    parser.add_argument("--g1", type=float, default=0.85)
    parser.add_argument("--g2", type=float, default=0.65)
    parser.add_argument("--g3", type=float, default=0.05)
    parser.add_argument("--conf", type=float, default=0.25, help="confidence used for the false-alarm gate")
    parser.add_argument("--copy-to", type=Path, default=Path("/kaggle/working/fall-yolo26n.pt"))
    parser.add_argument("--exist-ok", action="store_true", help="overwrite an existing run folder")
    parser.add_argument("--skip-train", action="store_true", help="only run gates on an existing best.pt")
    parser.add_argument(
        "--weights",
        type=Path,
        default=None,
        help="checkpoint for --skip-train (default: <project>/<name>/weights/best.pt)",
    )
    args = parser.parse_args()

    if not args.data.exists():
        raise SystemExit(f"data.yaml not found: {args.data}")

    run_dir = args.project / args.name
    best = args.weights or (run_dir / "weights" / "best.pt")
    errors: list[str] = []

    if not args.skip_train:
        model = YOLO(args.model)
        train_kwargs = dict(
            data=str(args.data),
            imgsz=args.imgsz,
            epochs=args.epochs,
            batch=args.batch,
            device=args.device,
            lr0=0.01,
            cos_lr=True,
            warmup_epochs=3,
            mosaic=1.0,
            close_mosaic=10,
            mixup=0.1,
            scale=0.5,
            translate=0.1,
            fliplr=0.5,
            hsv_v=0.4,
            patience=args.patience,
            save_period=5,
            amp=True,
            workers=args.workers,
            project=str(args.project),
            name=args.name,
            exist_ok=args.exist_ok,
        )
        model.train(**train_kwargs)
        best = run_dir / "weights" / "best.pt"

    if not best.exists():
        raise SystemExit(f"best.pt is missing: {best}")

    # Survive any later crash: weights are already in Output.
    args.copy_to.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(best, args.copy_to)
    print(f"copied best.pt -> {args.copy_to}", flush=True)

    trained = YOLO(str(best))
    eval_project = run_dir / "eval"
    data_dir = args.data.parent

    val_metrics = None
    try:
        clear_cuda()
        val_metrics = trained.val(
            data=str(args.data),
            split="val",
            imgsz=args.imgsz,
            verbose=False,
            project=str(eval_project),
            name="val",
            exist_ok=True,
        )
    except Exception as exc:
        errors.append(f"G1/val failed: {exc}")
        traceback.print_exc()

    test_metrics = None
    test_dir = data_dir / "images" / "test"
    has_test = test_dir.is_dir() and any(test_dir.iterdir())
    if has_test:
        try:
            clear_cuda()
            test_metrics = trained.val(
                data=str(args.data),
                split="test",
                imgsz=args.imgsz,
                verbose=False,
                project=str(eval_project),
                name="test",
                exist_ok=True,
            )
        except Exception as exc:
            errors.append(f"G2/test failed: {exc}")
            traceback.print_exc()
    else:
        errors.append("no test split (Le2i missing)")

    background_dir = data_dir / "background"
    fall_alarms = 0
    any_alarms = 0
    n_background = 0
    try:
        fall_alarms, any_alarms, n_background = background_false_alarms(
            trained, background_dir, args.conf, args.imgsz
        )
    except Exception as exc:
        errors.append(f"G3/background failed: {exc}")
        traceback.print_exc()

    fall_fpr = fall_alarms / n_background if n_background else None
    any_fpr = any_alarms / n_background if n_background else None

    g1 = evaluate_gate(
        "G1 subject-split mAP50",
        None if val_metrics is None else float(val_metrics.box.map50),
        args.g1,
        True,
    )
    g2 = evaluate_gate(
        "G2 unseen-room mAP50",
        None if test_metrics is None else float(test_metrics.box.map50),
        args.g2,
        True,
    )
    if n_background:
        g3 = evaluate_gate("G3 fall-class background FPR", fall_fpr, args.g3, False)
    else:
        g3 = evaluate_gate("G3 fall-class background FPR", None, args.g3, False)
        g3["skipped"] = "no background images"

    gates = [g1, g2, g3]
    report = {
        "best_checkpoint": str(best),
        "copied_to": str(args.copy_to),
        "background_images": n_background,
        "background_fall_alarms": fall_alarms,
        "background_any_box_alarms": any_alarms,
        "background_fall_fpr": None if fall_fpr is None else round(fall_fpr, 4),
        "background_any_box_fpr": None if any_fpr is None else round(any_fpr, 4),
        "val": (
            {
                "mAP50": round(float(val_metrics.box.map50), 4),
                "mAP50-95": round(float(val_metrics.box.map), 4),
                "precision": round(float(val_metrics.box.mp), 4),
                "recall": round(float(val_metrics.box.mr), 4),
            }
            if val_metrics is not None
            else None
        ),
        "test": (
            {
                "mAP50": round(float(test_metrics.box.map50), 4),
                "mAP50-95": round(float(test_metrics.box.map), 4),
                "precision": round(float(test_metrics.box.mp), 4),
                "recall": round(float(test_metrics.box.mr), 4),
            }
            if test_metrics is not None
            else None
        ),
        "gates": gates,
        "all_passed": all(gate.get("passed") for gate in gates),
        "errors": errors,
    }
    write_report(run_dir / "gates.json", report)
    write_report(args.copy_to.parent / "gates.json", report)

    print("\n=== results ===", flush=True)
    print(f"best checkpoint : {best}", flush=True)
    print(f"copied to       : {args.copy_to}", flush=True)
    print(f"val  mAP50      : {report['val']['mAP50'] if report['val'] else 'n/a'}", flush=True)
    print(f"test mAP50      : {report['test']['mAP50'] if report['test'] else 'n/a'}", flush=True)
    if n_background:
        print(
            f"fall-class FPR  : {fall_fpr:.4f} ({fall_alarms}/{n_background})",
            flush=True,
        )
        print(
            f"any-box FPR     : {any_fpr:.4f} ({any_alarms}/{n_background})",
            flush=True,
        )
    else:
        print("background FPR  : n/a", flush=True)
    print("\n=== gates ===", flush=True)
    for gate in gates:
        status = "PASS" if gate.get("passed") else "FAIL"
        print(
            f"  [{status}] {gate['gate']}: {gate['value']} {gate['rule']} {gate['threshold']}",
            flush=True,
        )
    if errors:
        print("\n=== errors (weights were still saved) ===", flush=True)
        for item in errors:
            print(f"  - {item}", flush=True)
    print("\nNEXT: read backend/scripts/fall/README.md strategy section.", flush=True)


if __name__ == "__main__":
    main()
