"""Build a 3-class YOLO fall dataset for YOLO26n fine-tuning.

Classes (fixed):
  0 fallen
  1 sitting
  2 standing

Merge one or more YOLO-format exports (Roboflow / Ultralytics layout).
Each source can remap its own class names or ids onto the three above.

Example (Kaggle) — use PATH::remap (double colon so Windows drives stay intact):
  python prepare_fall_yolo26.py \\
    --source /kaggle/input/fall-detection-ca3o8::Fall-Detected=fallen \\
    --source /kaggle/input/human-fall-3::Fallen=fallen,Sitting=sitting,Standing=standing \\
    --out /kaggle/working/fall_yolo26
"""

from __future__ import annotations

import argparse
import random
import shutil
from collections import Counter
from pathlib import Path

from PIL import Image

CLASS_NAMES = ("fallen", "sitting", "standing")
NAME_TO_ID = {name: i for i, name in enumerate(CLASS_NAMES)}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def parse_remap(text: str) -> dict[str, int]:
    """Parse 'Fall-Detected=fallen,Sitting=sitting' or '0=fallen,1=sitting'."""
    remap: dict[str, int] = {}
    if not text:
        return remap
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise SystemExit(f"bad remap token '{part}' (need From=to)")
        src, dst = part.split("=", 1)
        src, dst = src.strip(), dst.strip().lower()
        if dst not in NAME_TO_ID:
            raise SystemExit(f"unknown target class '{dst}' (use {CLASS_NAMES})")
        remap[src] = NAME_TO_ID[dst]
    return remap


def parse_source(spec: str) -> tuple[Path, dict[str, int]]:
    if "::" in spec:
        path_part, remap_part = spec.split("::", 1)
        root = Path(path_part)
        remap = parse_remap(remap_part)
    else:
        root = Path(spec)
        remap = {}
    if not root.exists():
        raise SystemExit(f"source not found: {root}")
    return root.resolve(), remap


def discover_pairs(root: Path) -> list[tuple[Path, Path, str]]:
    """Return (image, label, split_hint) pairs under a YOLO export root."""
    pairs: list[tuple[Path, Path, str]] = []

    # Layout A: root/{train,valid,val,test}/{images,labels}
    for split_name in ("train", "valid", "val", "test"):
        img_dir = root / split_name / "images"
        lbl_dir = root / split_name / "labels"
        if img_dir.is_dir() and lbl_dir.is_dir():
            hint = "train" if split_name == "train" else "val"
            for img in img_dir.rglob("*"):
                if img.suffix.lower() not in IMAGE_EXTS:
                    continue
                lbl = lbl_dir / f"{img.stem}.txt"
                if lbl.is_file():
                    pairs.append((img, lbl, hint))

    if pairs:
        return pairs

    # Layout B: root/{images,labels}/{train,val,...}
    for split_name in ("train", "valid", "val", "test"):
        img_dir = root / "images" / split_name
        lbl_dir = root / "labels" / split_name
        if img_dir.is_dir() and lbl_dir.is_dir():
            hint = "train" if split_name == "train" else "val"
            for img in img_dir.rglob("*"):
                if img.suffix.lower() not in IMAGE_EXTS:
                    continue
                lbl = lbl_dir / f"{img.stem}.txt"
                if lbl.is_file():
                    pairs.append((img, lbl, hint))

    if pairs:
        return pairs

    # Layout C: flat images/ + labels/
    img_dir = root / "images"
    lbl_dir = root / "labels"
    if img_dir.is_dir() and lbl_dir.is_dir():
        for img in img_dir.rglob("*"):
            if img.suffix.lower() not in IMAGE_EXTS:
                continue
            lbl = lbl_dir / f"{img.stem}.txt"
            if not lbl.is_file():
                # also try same relative subdir
                rel = img.relative_to(img_dir)
                lbl = lbl_dir / rel.with_suffix(".txt")
            if lbl.is_file():
                pairs.append((img, lbl, "train"))

    if not pairs:
        raise SystemExit(f"no YOLO image/label pairs under {root}")
    return pairs


def load_data_yaml_names(root: Path) -> dict[int, str]:
    """Best-effort read of class names from data.yaml / data.yml near root."""
    for name in ("data.yaml", "data.yml", "dataset.yaml"):
        for path in [root / name, *root.glob(f"**/{name}")]:
            if not path.is_file():
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            names: dict[int, str] = {}
            # names: ['a', 'b'] or names:\n  0: a
            if "names:" not in text:
                continue
            after = text.split("names:", 1)[1]
            # list form
            if "[" in after.split("\n", 1)[0]:
                line = after.split("\n", 1)[0]
                inner = line[line.find("[") + 1 : line.rfind("]")]
                items = [x.strip().strip("'\"") for x in inner.split(",") if x.strip()]
                return {i: n for i, n in enumerate(items)}
            # map form
            for line in after.splitlines()[1:]:
                stripped = line.strip()
                if not stripped or stripped.startswith("#"):
                    continue
                if ":" not in stripped:
                    break
                if stripped.startswith("-"):
                    # yaml list under names
                    continue
                key, val = stripped.split(":", 1)
                key, val = key.strip(), val.strip().strip("'\"")
                if key.isdigit():
                    names[int(key)] = val
                else:
                    # stopped being a names block
                    if names:
                        break
            if names:
                return names
    return {}


def convert_label(
    src_label: Path,
    dst_label: Path,
    id_remap: dict[int, int],
) -> int:
    """Rewrite a YOLO label file. Returns number of boxes kept."""
    lines_out: list[str] = []
    text = src_label.read_text(encoding="utf-8", errors="ignore").strip()
    if not text:
        dst_label.write_text("", encoding="utf-8")
        return 0
    for line in text.splitlines():
        parts = line.strip().split()
        if len(parts) < 5:
            continue
        try:
            old_id = int(float(parts[0]))
        except ValueError:
            continue
        if old_id not in id_remap:
            continue
        new_id = id_remap[old_id]
        lines_out.append(" ".join([str(new_id), *parts[1:5]]))
    dst_label.write_text("\n".join(lines_out) + ("\n" if lines_out else ""), encoding="utf-8")
    return len(lines_out)


def build_id_remap(root: Path, name_remap: dict[str, int]) -> dict[int, int]:
    """Map source class ids -> 0/1/2 using name remap and/or numeric keys."""
    yaml_names = load_data_yaml_names(root)
    id_remap: dict[int, int] = {}

    if not name_remap:
        # default: assume already fallen/sitting/standing or 0/1/2
        if yaml_names:
            for i, n in yaml_names.items():
                key = n.strip().lower().replace(" ", "-").replace("_", "-")
                aliases = {
                    "fallen": "fallen",
                    "fall": "fallen",
                    "fall-detected": "fallen",
                    "falling": "fallen",
                    "laying": "fallen",
                    "lying": "fallen",
                    "fallen-person": "fallen",
                    "fallen_person": "fallen",
                    "sitting": "sitting",
                    "sit": "sitting",
                    "standing": "standing",
                    "stand": "standing",
                    "walking": "standing",
                    "person": "standing",
                }
                # normalize underscores already handled
                key2 = key.replace("_", "-")
                target = aliases.get(key2)
                if target:
                    id_remap[i] = NAME_TO_ID[target]
        else:
            id_remap = {0: 0, 1: 1, 2: 2}
        if not id_remap:
            raise SystemExit(
                f"could not infer class map for {root}; pass explicit remap "
                f"e.g. --source {root}:Fall-Detected=fallen"
            )
        return id_remap

    # Explicit remap: keys may be names or numeric ids
    for src, dst_id in name_remap.items():
        if src.isdigit():
            id_remap[int(src)] = dst_id
            continue
        # match against yaml names (case-insensitive)
        matched = False
        for i, n in yaml_names.items():
            if n.strip().lower() == src.lower() or n.strip().lower().replace(" ", "-") == src.lower().replace("_", "-"):
                id_remap[i] = dst_id
                matched = True
        if not matched and yaml_names:
            # still allow name→id if user listed names that match loosely
            for i, n in yaml_names.items():
                if src.lower() in n.lower() or n.lower() in src.lower():
                    id_remap[i] = dst_id
                    matched = True
        if not matched and not yaml_names:
            raise SystemExit(
                f"remap key '{src}' needs data.yaml names under {root}, "
                "or use numeric ids like 0=fallen"
            )
        if not matched:
            raise SystemExit(f"remap key '{src}' not found in names {yaml_names} under {root}")
    return id_remap


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "--source",
        action="append",
        required=True,
        help="PATH or PATH::ClassA=fallen,ClassB=sitting (repeatable)",
    )
    parser.add_argument("--out", type=Path, required=True, help="output dataset root")
    parser.add_argument("--val-ratio", type=float, default=0.15, help="val fraction when source has no val split")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--clean", action="store_true", help="delete --out before writing")
    parser.add_argument("--max-per-source", type=int, default=0, help="optional cap per source (0=all)")
    args = parser.parse_args()

    out: Path = args.out.resolve()
    if args.clean and out.exists():
        shutil.rmtree(out)

    for split in ("train", "val"):
        ensure_dir(out / "images" / split)
        ensure_dir(out / "labels" / split)

    rng = random.Random(args.seed)
    class_counts: Counter[str] = Counter()
    total_images = 0
    skipped_empty = 0

    for spec in args.source:
        root, name_remap = parse_source(spec)
        id_remap = build_id_remap(root, name_remap)
        pairs = discover_pairs(root)
        if args.max_per_source > 0 and len(pairs) > args.max_per_source:
            pairs = rng.sample(pairs, args.max_per_source)

        # If every pair claims train, carve a val split
        has_val = any(h == "val" for _, _, h in pairs)
        if not has_val:
            rng.shuffle(pairs)
            n_val = max(1, int(len(pairs) * args.val_ratio)) if len(pairs) > 5 else 0
            pairs = [
                (img, lbl, "val" if i < n_val else "train")
                for i, (img, lbl, _) in enumerate(pairs)
            ]

        print(f"source {root}")
        print(f"  pairs={len(pairs)} id_remap={id_remap}")

        for img, lbl, split in pairs:
            # verify image opens
            try:
                with Image.open(img) as im:
                    im.verify()
            except Exception:
                continue

            stem = f"{root.name}_{img.stem}_{total_images:06d}"
            dst_img = out / "images" / split / f"{stem}{img.suffix.lower()}"
            dst_lbl = out / "labels" / split / f"{stem}.txt"
            n_boxes = convert_label(lbl, dst_lbl, id_remap)
            if n_boxes == 0:
                skipped_empty += 1
                if dst_lbl.exists():
                    dst_lbl.unlink()
                continue
            shutil.copy2(img, dst_img)
            # count classes from written label
            for line in dst_lbl.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                cid = int(float(line.split()[0]))
                class_counts[CLASS_NAMES[cid]] += 1
            total_images += 1

    if total_images == 0:
        raise SystemExit("no images written — check --source paths and remaps")

    yaml_path = out / "data.yaml"
    yaml_path.write_text(
        "\n".join(
            [
                f"path: {out.as_posix()}",
                "train: images/train",
                "val: images/val",
                f"nc: {len(CLASS_NAMES)}",
                "names:",
                *[f"  {i}: {n}" for i, n in enumerate(CLASS_NAMES)],
                "",
            ]
        ),
        encoding="utf-8",
    )

    n_train = len(list((out / "images" / "train").glob("*")))
    n_val = len(list((out / "images" / "val").glob("*")))
    print("---")
    print(f"out          : {out}")
    print(f"images       : {total_images} (train={n_train} val={n_val})")
    print(f"skipped empty: {skipped_empty}")
    print(f"box counts   : {dict(class_counts)}")
    print(f"data.yaml    : {yaml_path}")


if __name__ == "__main__":
    main()
