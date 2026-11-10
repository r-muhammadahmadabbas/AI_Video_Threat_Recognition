"""Merge the labeled weapon detection folders into one YOLO dataset.

Included:
  Pistol detection XML  -> firearm
  Knife detection XML   -> melee_weapon
  Sohas YOLO labels     -> firearm, melee_weapon, and the lookalikes

The Sohas test split is the holdout. An image whose bytes match a holdout
image is never copied into train or val. Classification folders are not read.

Run from the repository root:

    python backend/scripts/prepare_weapon_dataset.py
"""

from __future__ import annotations

import hashlib
import random
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "data" / "weapons"
OUTPUT = ROOT / "data" / "weapons_yolo"

NAMES = ["firearm", "melee_weapon", "smartphone", "purse", "bill", "card"]
SOHAS_TO_OURS = {0: 0, 1: 2, 2: 1, 3: 3, 4: 4, 5: 5}
VAL_FRACTION = 0.1
SEED = 26

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def _hash(path: Path) -> str:
    digest = hashlib.sha1()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _yolo_line(class_id: int, box: tuple[float, float, float, float], width: float, height: float) -> str | None:
    xmin, ymin, xmax, ymax = box
    xmin = min(max(xmin, 0.0), width)
    xmax = min(max(xmax, 0.0), width)
    ymin = min(max(ymin, 0.0), height)
    ymax = min(max(ymax, 0.0), height)
    if xmax - xmin < 1 or ymax - ymin < 1:
        return None
    cx = ((xmin + xmax) / 2) / width
    cy = ((ymin + ymax) / 2) / height
    bw = (xmax - xmin) / width
    bh = (ymax - ymin) / height
    return f"{class_id} {cx:.6f} {cy:.6f} {bw:.6f} {bh:.6f}"


def _pascal_labels(xml_path: Path, image_path: Path, class_id: int) -> list[str]:
    root = ET.parse(xml_path).getroot()
    with Image.open(image_path) as image:
        width, height = image.size
    lines: list[str] = []
    for obj in root.findall("object"):
        box = obj.find("bndbox")
        if box is None:
            continue
        line = _yolo_line(
            class_id,
            (
                float(box.findtext("xmin") or 0),
                float(box.findtext("ymin") or 0),
                float(box.findtext("xmax") or 0),
                float(box.findtext("ymax") or 0),
            ),
            float(width),
            float(height),
        )
        if line is not None:
            lines.append(line)
    return lines


def _sohas_labels(label_path: Path) -> list[str]:
    lines: list[str] = []
    for raw in label_path.read_text(encoding="utf-8").splitlines():
        parts = raw.split()
        if len(parts) != 5:
            continue
        class_id = SOHAS_TO_OURS[int(parts[0])]
        lines.append(class_id.__str__() + " " + " ".join(parts[1:]))
    return lines


def _write_split(split: str, items: list[tuple[Path, list[str]]]) -> None:
    image_dir = OUTPUT / "images" / split
    label_dir = OUTPUT / "labels" / split
    image_dir.mkdir(parents=True, exist_ok=True)
    label_dir.mkdir(parents=True, exist_ok=True)
    for index, (image_path, lines) in enumerate(items):
        name = f"{split}_{index:05d}{image_path.suffix.lower()}"
        shutil.copy2(image_path, image_dir / name)
        (label_dir / f"{Path(name).stem}.txt").write_text(
            "\n".join(lines) + ("\n" if lines else ""),
            encoding="utf-8",
        )


def main() -> None:
    sohas = SOURCE / "Weapons and similar handled objects" / "Sohas_weapon-Detection-YOLOv5" / "obj_train_data"
    holdout: list[tuple[Path, list[str]]] = []
    holdout_hashes: set[str] = set()
    for image_path in sorted((sohas / "images" / "test").iterdir()):
        if image_path.suffix.lower() not in IMAGE_SUFFIXES:
            continue
        label_path = sohas / "labels" / "test" / f"{image_path.stem}.txt"
        holdout.append((image_path, _sohas_labels(label_path)))
        holdout_hashes.add(_hash(image_path))

    train: list[tuple[Path, list[str]]] = []
    seen: set[str] = set(holdout_hashes)

    def add(image_path: Path, lines: list[str]) -> None:
        if not lines:
            return
        digest = _hash(image_path)
        if digest in seen:
            return
        seen.add(digest)
        train.append((image_path, lines))

    for image_path in sorted((sohas / "images" / "train").iterdir()):
        if image_path.suffix.lower() not in IMAGE_SUFFIXES:
            continue
        label_path = sohas / "labels" / "train" / f"{image_path.stem}.txt"
        add(image_path, _sohas_labels(label_path))

    pistol_images = SOURCE / "Pistol detection" / "Weapons"
    pistol_xml = SOURCE / "Pistol detection" / "xmls"
    for image_path in sorted(pistol_images.glob("*.jpg")):
        add(image_path, _pascal_labels(pistol_xml / f"{image_path.stem}.xml", image_path, 0))

    knife_images = SOURCE / "Knife_detection" / "Images"
    knife_xml = SOURCE / "Knife_detection" / "annotations"
    for image_path in sorted(knife_images.glob("*.jpg")):
        add(image_path, _pascal_labels(knife_xml / f"{image_path.stem}.xml", image_path, 1))

    random.Random(SEED).shuffle(train)
    val_count = max(1, int(len(train) * VAL_FRACTION))
    val, train = train[:val_count], train[val_count:]

    if OUTPUT.exists():
        shutil.rmtree(OUTPUT)
    _write_split("train", train)
    _write_split("val", val)
    _write_split("holdout", holdout)

    (OUTPUT / "data.yaml").write_text(
        "\n".join(
            [
                f"path: {OUTPUT.as_posix()}",
                "train: images/train",
                "val: images/val",
                "names:",
                *[f"  {index}: {name}" for index, name in enumerate(NAMES)],
                "",
            ]
        ),
        encoding="utf-8",
    )
    print(f"train={len(train)} val={len(val)} holdout={len(holdout)} -> {OUTPUT}")


if __name__ == "__main__":
    main()
