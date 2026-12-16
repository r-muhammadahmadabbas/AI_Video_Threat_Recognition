# Weapons-only accuracy loop

**Scope:** firearm / melee only. Do not touch fall or violence weights in this loop.

## Baseline (open-source test)

**Active for testing:** `backend/models/model/weapon-opensource-yolov8n.pt`  
Source: [Subh775/Firearm_Detection_Yolov8n](https://huggingface.co/Subh775/Firearm_Detection_Yolov8n) (YOLOv8n, Gun class, Apache-2.0).

Also downloaded (gun+knife, optional):  
`weapon-opensource-yolo11m-gun-knife.pt` ← [wuhp/guns-100-11m](https://huggingface.co/wuhp/guns-100-11m)

Switch in `backend/.env`:

```env
MODEL_WEAPON_MODEL_PATH=./models/model/weapon-opensource-yolov8n.pt
# or
MODEL_WEAPON_MODEL_PATH=./models/model/weapon-opensource-yolo11m-gun-knife.pt
# old in-house:
# MODEL_WEAPON_MODEL_PATH=./models/model/weapon-yolo26n.pt
```

Restart API after changing. Product floors still apply: firearm ≥ 0.55, temporal window 2.

## Step A — Freeze a scoreboard (you)

Put **15–25 clips** you already understand into:

```
data/accuracy/weapons/
  real_gun/          # must detect
  hard_negative/     # must NOT alert (phone, hand, tool, glare…)
  notes.txt          # one line per clip: expected yes/no
```

This set does not change while you tune.

## Step B — Collect failures

1. Upload clips on Detect  
2. Review inbox: `python backend/scripts/review/review_inbox.py`  
3. For weapons: `n` = false gun/knife, `y` = real weapon  

Prefer marking frames whose JSON `rule` is `weapon`.

Target before retrain: **≥50 hard-negative frames** (phones, hands, tools) plus any **missed real guns** you can label.

## Step C — Merge + fine-tune

```bash
python backend/scripts/weapon/merge_review_hardneg.py
```

That copies weapon-related review samples into `data/weapons_yolo_ft/` next to a copy of the existing YOLO layout, then:

```bash
# local or Kaggle — start FROM current weapon weights
yolo detect train
  model=backend/models/model/weapon-yolo26n.pt
  data=data/weapons_yolo_ft/data.yaml
  epochs=30 imgsz=640 batch=16
  name=weapon_ft_v1
```

Copy best → `backend/models/model/weapon-yolo26n-ft-candidate.pt`.

## Step D — Ship only if scoreboard improves

Run the frozen clips before/after. Keep candidate only if:

- fewer FPs on `hard_negative/`
- real guns on `real_gun/` still fire

Then replace `weapon-yolo26n.pt` (keep a `.bak`).

## Out of scope this loop

Fall model, person-down geometry, violence thresholds, UI polish.
