"""Fine-tune YOLO26n on the 3-class fall dataset, then run ship gates.

Classes:
  0 fallen   <- product alert class
  1 sitting
  2 standing

Gates:
  G1  val mAP50                                              >= --g1 (default 0.80)
  G2  fallen recall on val (class 0)                         >= --g2 (default 0.70)
  G3  fallen false-positive rate on non-fall val images      <= --g3 (default 0.05)

Weights are copied to --copy-to as soon as training finishes, before gates.
Predict never loads a giant Python list of paths (streams a folder instead).

Example (Kaggle):
  python train_fall_yolo26.py \\
    --data /kaggle/working/fall_yolo26/data.yaml \\
    --copy-to /kaggle/working/fall-yolo26n-v2-candidate.pt \\
    --device 0
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from ultralytics import YOLO

FALLEN_ID = 0


def evaluate_gate(name: str, value: float | None, threshold: float, higher_is_better: bool) -> bool:
    if value is None:
        print(f"{name}: SKIP (no value)")
        return False
    ok = value >= threshold if higher_is_better else value <= threshold
    cmp = ">=" if higher_is_better else "<="
    status = "PASS" if ok else "FAIL"
    print(f"{name}: {value:.4f} {cmp} {threshold:.4f}  -> {status}")
    return ok


def fallen_fpr_on_nonfall_images(
    model: YOLO,
    data_yaml: Path,
    conf: float,
    device: str,
    batch: int,
) -> tuple[float | None, int, int]:
    """Fraction of val images that have sitting/standing boxes but NO fallen GT,
    where the model still predicts fallen.

    Uses label files next to the val image tree.
    """
    # Resolve val image dir from yaml
    text = data_yaml.read_text(encoding="utf-8")
    root = data_yaml.parent
    val_rel = None
    path_root = root
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("path:"):
            path_root = Path(line.split(":", 1)[1].strip())
        if line.startswith("val:"):
            val_rel = line.split(":", 1)[1].strip()
    if not val_rel:
        return None, 0, 0
    img_dir = path_root / val_rel
    if not img_dir.is_dir():
        img_dir = root / val_rel
    lbl_dir = Path(str(img_dir).replace("images", "labels"))
    if not lbl_dir.is_dir():
        # Ultralytics layout images/val -> labels/val
        lbl_dir = path_root / "labels" / "val"
    if not img_dir.is_dir() or not lbl_dir.is_dir():
        print(f"G3: cannot find val images/labels ({img_dir}, {lbl_dir})")
        return None, 0, 0

    nonfall_images: list[Path] = []
    for img in sorted(img_dir.glob("*")):
        if img.suffix.lower() not in {".jpg", ".jpeg", ".png", ".bmp", ".webp"}:
            continue
        lbl = lbl_dir / f"{img.stem}.txt"
        if not lbl.is_file():
            continue
        ids = []
        for line in lbl.read_text(encoding="utf-8").splitlines():
            if line.strip():
                ids.append(int(float(line.split()[0])))
        if not ids:
            continue
        if FALLEN_ID in ids:
            continue
        # only sitting/standing present
        if all(i in (1, 2) for i in ids):
            nonfall_images.append(img)

    if not nonfall_images:
        print("G3: no sitting/standing-only val images found")
        return None, 0, 0

    # Stream in small batches — never pass the full list as one Ultralytics batch.
    alarms = 0
    for i in range(0, len(nonfall_images), batch):
        chunk = nonfall_images[i : i + batch]
        # predict one path at a time inside chunk via folder is hard; use loop of singles
        for path in chunk:
            result = model.predict(
                source=str(path),
                conf=conf,
                device=device,
                verbose=False,
            )[0]
            if result.boxes is None or len(result.boxes) == 0:
                continue
            classes = [int(c) for c in result.boxes.cls.tolist()]
            if FALLEN_ID in classes:
                alarms += 1

    fpr = alarms / len(nonfall_images)
    return fpr, alarms, len(nonfall_images)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", type=Path, required=True, help="path to data.yaml")
    parser.add_argument("--model", default="yolo26n.pt", help="pretrained checkpoint")
    parser.add_argument("--epochs", type=int, default=100)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--device", default="0")
    parser.add_argument("--project", type=Path, default=Path("/kaggle/working/runs/fall"))
    parser.add_argument("--name", default="yolo26n_v2")
    parser.add_argument("--copy-to", type=Path, required=True, help="where to save candidate weights")
    parser.add_argument("--conf", type=float, default=0.40, help="conf for G3 predict")
    parser.add_argument("--g1", type=float, default=0.80, help="min val mAP50")
    parser.add_argument("--g2", type=float, default=0.70, help="min fallen (cls0) recall")
    parser.add_argument("--g3", type=float, default=0.05, help="max fallen FPR on non-fall val")
    parser.add_argument("--g3-batch", type=int, default=8)
    parser.add_argument("--skip-train", action="store_true")
    parser.add_argument("--weights", type=Path, default=None, help="checkpoint for --skip-train")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    data = args.data.resolve()
    if not data.is_file():
        raise SystemExit(f"data.yaml missing: {data}")

    args.project.mkdir(parents=True, exist_ok=True)
    run_dir = args.project / args.name

    if args.skip_train:
        best = args.weights or (run_dir / "weights" / "best.pt")
        if not best.is_file():
            raise SystemExit(f"weights missing: {best}")
    else:
        model = YOLO(args.model)
        model.train(
            data=str(data),
            epochs=args.epochs,
            imgsz=args.imgsz,
            batch=args.batch,
            device=args.device,
            project=str(args.project),
            name=args.name,
            exist_ok=True,
            workers=args.workers,
            seed=args.seed,
            pretrained=True,
            plots=True,
        )
        best = run_dir / "weights" / "best.pt"
        if not best.is_file():
            raise SystemExit(f"best.pt missing after train: {best}")

    args.copy_to.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(best, args.copy_to)
    print(f"copied best.pt -> {args.copy_to}", flush=True)

    model = YOLO(str(best))

    # G1 / G2 from Ultralytics val
    metrics = model.val(data=str(data), device=args.device, split="val", plots=False, verbose=False)
    map50 = float(getattr(metrics.box, "map50", 0.0) or 0.0)

    fallen_recall = None
    try:
        # class-wise recall: ultralytics BoxMetrics
        recalls = getattr(metrics.box, "r", None)
        if recalls is not None:
            import numpy as np

            arr = np.asarray(recalls).reshape(-1)
            if arr.size > FALLEN_ID:
                fallen_recall = float(arr[FALLEN_ID])
    except Exception as exc:  # noqa: BLE001
        print(f"G2: could not read class recall ({exc})")

    g1 = evaluate_gate("G1 val mAP50", map50, args.g1, True)
    g2 = evaluate_gate("G2 fallen recall", fallen_recall, args.g2, True)

    fpr, alarms, n_nf = fallen_fpr_on_nonfall_images(
        model, data, args.conf, args.device, args.g3_batch
    )
    if fpr is not None:
        print(f"G3 detail: fallen alarms {alarms}/{n_nf} non-fall val images")
    g3 = evaluate_gate("G3 fallen FPR on sitting/standing", fpr, args.g3, False)

    report = {
        "weights": str(args.copy_to),
        "map50": map50,
        "fallen_recall": fallen_recall,
        "fallen_fpr_nonfall": fpr,
        "g1_pass": g1,
        "g2_pass": g2,
        "g3_pass": g3,
        "all_pass": bool(g1 and g2 and g3),
    }
    report_path = args.copy_to.with_suffix(".report.json")
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    if not report["all_pass"]:
        raise SystemExit("GATES_FAILED")


if __name__ == "__main__":
    main()
