"""Merge weapon-related review samples into a fine-tune YOLO folder.

- negatives/  → background images (empty labels) when rule looks like weapon FP
- positives/  → keep as-is only if rule is weapon (boxes from JSON bbox if present)

Does not modify the original weapons_yolo dataset. Writes:

    data/weapons_yolo_ft/{images,labels}/{train,val} + data.yaml

Run from repo root:

    python backend/scripts/weapon/merge_review_hardneg.py
"""

from __future__ import annotations

import json
import random
import shutil
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
REVIEW = ROOT / "data" / "review"
BASE = ROOT / "data" / "weapons_yolo"
OUT = ROOT / "data" / "weapons_yolo_ft"
NAMES = ["firearm", "melee_weapon", "smartphone", "purse", "bill", "card"]
WEAPON_RULES = {"weapon"}
SEED = 26
VAL_FRACTION = 0.1


def _is_weapon_meta(meta: dict) -> bool:
    rule = str(meta.get("rule") or "").lower()
    if rule in WEAPON_RULES:
        return True
    details = meta.get("details") or {}
    event = str(details.get("event") or "").lower()
    return event == "weapon" or "weapon" in rule


def _yolo_from_bbox(
    bbox: list[float], width: int, height: int, class_id: int = 0
) -> str | None:
    if len(bbox) < 4 or width <= 0 or height <= 0:
        return None
    x1, y1, x2, y2 = (float(v) for v in bbox[:4])
    x1, x2 = max(0.0, min(x1, width)), max(0.0, min(x2, width))
    y1, y2 = max(0.0, min(y1, height)), max(0.0, min(y2, height))
    if x2 - x1 < 1 or y2 - y1 < 1:
        return None
    cx = ((x1 + x2) / 2.0) / width
    cy = ((y1 + y2) / 2.0) / height
    bw = (x2 - x1) / width
    bh = (y2 - y1) / height
    return f"{class_id} {cx:.6f} {cy:.6f} {bw:.6f} {bh:.6f}"


def _load_meta(image: Path) -> dict:
    path = image.with_suffix(".json")
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _copy_base() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    if BASE.exists() and (BASE / "data.yaml").is_file():
        shutil.copytree(BASE, OUT)
        return
    for split in ("train", "val"):
        (OUT / "images" / split).mkdir(parents=True, exist_ok=True)
        (OUT / "labels" / split).mkdir(parents=True, exist_ok=True)
    (OUT / "data.yaml").write_text(
        "\n".join(
            [
                f"path: {OUT.as_posix()}",
                "train: images/train",
                "val: images/val",
                f"names: {NAMES}",
            ]
        )
        + "\n",
        encoding="utf-8",
    )


def _add_pair(image: Path, label_text: str, split: str) -> None:
    stem = f"review_{image.stem}"
    dest_img = OUT / "images" / split / f"{stem}{image.suffix.lower()}"
    dest_lbl = OUT / "labels" / split / f"{stem}.txt"
    shutil.copy2(image, dest_img)
    dest_lbl.write_text(label_text, encoding="utf-8")


def main() -> None:
    _copy_base()
    rng = random.Random(SEED)

    neg_imgs = sorted((REVIEW / "negatives").glob("*.jpg"))
    pos_imgs = sorted((REVIEW / "positives").glob("*.jpg"))

    weapon_negs = []
    for image in neg_imgs:
        meta = _load_meta(image)
        if _is_weapon_meta(meta) or not meta:
            # Unscoped negatives still useful as background for weapon FT.
            weapon_negs.append(image)

    weapon_pos = []
    for image in pos_imgs:
        meta = _load_meta(image)
        if _is_weapon_meta(meta):
            weapon_pos.append((image, meta))

    extras: list[tuple[Path, str]] = []
    for image in weapon_negs:
        extras.append((image, ""))  # background

    for image, meta in weapon_pos:
        details = meta.get("details") or {}
        bbox = details.get("bbox")
        line = ""
        if isinstance(bbox, list):
            with Image.open(image) as im:
                width, height = im.size
            line = _yolo_from_bbox(bbox, width, height, class_id=0) or ""
        extras.append((image, (line + "\n") if line else ""))

    rng.shuffle(extras)
    n_val = max(1, int(len(extras) * VAL_FRACTION)) if extras else 0

    for index, (image, label_text) in enumerate(extras):
        split = "val" if index < n_val else "train"
        _add_pair(image, label_text, split)

    print(f"base: {BASE if BASE.exists() else '(empty scaffold)'}")
    print(f"added review samples: {len(extras)} -> {OUT}")
    print(f"  weapon-ish negatives: {len(weapon_negs)}")
    print(f"  weapon positives:     {len(weapon_pos)}")
    print("next: fine-tune from backend/models/model/weapon-yolo26n.pt")


if __name__ == "__main__":
    main()
