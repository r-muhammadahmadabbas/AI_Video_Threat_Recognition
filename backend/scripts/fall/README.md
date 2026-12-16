# Fall YOLO26n — new scripts only

Live product weights stay at `backend/models/fall/best.pt` until a candidate
beats them on URFD **with pose on**.

Old CAUCA/Le2i scripts (`train_fall.py`, `prepare_fall_dataset.py`) are
**deleted**. Do not revive them.

## Classes

```
0 fallen     # only this class alerts in product
1 sitting
2 standing
```

## Scripts

| File | Purpose |
|---|---|
| `prepare_fall_yolo26.py` | Merge Roboflow/YOLO exports → 3-class `data.yaml` |
| `train_fall_yolo26.py` | Train `yolo26n.pt`, copy weights, run G1/G2/G3 |
| `compare_fall_models.py` | Live vs candidate on URFD (raw fallen boxes) |
| `compare_fall_pose.py` | Live vs candidate on URFD **with pose / person_down** |

## Finalize plan (accuracy) — Plan A + fallback

**Locked:** live stays at `backend/models/fall/best.pt` until a candidate wins
the pose-on compare. V2 weights stay at
`backend/models/fall/fall-yolo26n-v2-candidate.pt` (do not delete).

### Status (Plan A passed — V2 shipped)

Pose-on URFD sample after strong-fall track seeding
(`workers/cv_worker/enrichment.py`):

| Model | Falls caught | ADL false alarms |
|---|---|---|
| Old live (YOLO11n) | 4/4 | 3/4 |
| **V2 (now `best.pt`)** | **4/4** | **1/4** |

Backup of pre-ship live weights: `backend/models/fall/best.pt.bak-pre-v2`.
Candidate copy also kept at `fall-yolo26n-v2-candidate.pt`.

### Plan A — fix association (done)

1. ~~Fix person-down so a **strong fall box** can still alert when the person
   track briefly breaks.~~ Seed orphan strong falls that overlap a person
   detection; skip if pose is upright.
2. Re-run:

```bash
python backend/scripts/fall/compare_fall_pose.py --device cpu
```

3. **Pass → ship V2** (done): falls ≥ live and ADL FAs ≤ live.
4. **Fail → start Plan B** (not needed unless regressions appear).

### Plan B — fallback (start if Plan A fails)

1. Buy / obtain **Simuletic commercial** hard negatives (sit/crouch/kneel).
2. Merge into `fall_yolo26` with `prepare_fall_yolo26.py`.
3. Fine-tune **from V2**, not from scratch:

```bash
# Kaggle Cell 2 — note --model points at the V2 candidate
!python {scripts}/train_fall_yolo26.py \
  --data /kaggle/working/fall_yolo26/data.yaml \
  --model /kaggle/working/fall-yolo26n-v2-candidate.pt \
  --epochs 50 \
  --batch 16 \
  --device 0 \
  --workers 2 \
  --project /kaggle/working/runs/fall \
  --name yolo26n_v3 \
  --copy-to /kaggle/working/fall-yolo26n-v3-candidate.pt
```

4. Download v3 → pose-on compare vs live → ship only if it beats live.

### Stop rules

- Do **not** retrain the same free merge again hoping G3 passes.
- Do **not** replace live without `compare_fall_pose.py` pass.
- If Plan A passes → skip Plan B. If Plan A fails → Plan B is mandatory next.

## Data plan

1. Roboflow `fall-detection-ca3o8` → remap Fall-Detected → fallen  
2. A Fallen/Sitting/Standing YOLO export → all three classes  
3. Optional: tiny Kaggle Fall/Walking/Sitting (~485)  
4. Optional: Simuletic HF 111 CC BY sample only  
5. URFD = **eval only**, never train  

Skip: GMDCSA24, FallVision, CAUCA+Le2i retrain, URFD as train.

## Kaggle workflow (fast disk)

`/kaggle/input` is slow. **Never train from input.** Do a **one-time** extract
into `/kaggle/working`, then train only from working.

Phase 2 already built `data/fall_yolo26` on this PC. Upload that folder (zip) as
a Kaggle dataset, plus `backend/scripts/fall` as a small scripts dataset.

### Cell 1 — one-time extract to fast disk

```python
from pathlib import Path
import shutil, zipfile

SRC = next(Path("/kaggle/input").rglob("data.yaml")).parent  # fall_yolo26 root in input
DST = Path("/kaggle/working/fall_yolo26")

if DST.exists():
    shutil.rmtree(DST)

# If input is already an unzipped folder:
if (SRC / "images").is_dir():
    print("copying dataset ->", DST)
    shutil.copytree(SRC, DST)
else:
    # If you uploaded a single .zip instead:
    zips = list(Path("/kaggle/input").rglob("*.zip"))
    assert zips, "no fall_yolo26 folder or zip found under /kaggle/input"
    print("extracting", zips[0], "->", DST)
    DST.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zips[0]) as zf:
        zf.extractall(DST)

# Rewrite data.yaml path to the fast copy
yaml = DST / "data.yaml"
text = yaml.read_text()
lines = []
for line in text.splitlines():
    if line.startswith("path:"):
        lines.append(f"path: {DST.as_posix()}")
    else:
        lines.append(line)
yaml.write_text("\n".join(lines) + "\n")
print("ready:", yaml)
print("train images:", len(list((DST / "images" / "train").glob("*"))))
print("val images:", len(list((DST / "images" / "val").glob("*"))))
```

### Cell 2 — train from `/kaggle/working` only

```python
from pathlib import Path
scripts = next(Path("/kaggle/input").rglob("train_fall_yolo26.py")).parent
print(scripts)
```

```bash
!python {scripts}/train_fall_yolo26.py \
  --data /kaggle/working/fall_yolo26/data.yaml \
  --model yolo26n.pt \
  --epochs 100 \
  --batch 16 \
  --device 0 \
  --workers 2 \
  --project /kaggle/working/runs/fall \
  --name yolo26n_v2 \
  --copy-to /kaggle/working/fall-yolo26n-v2-candidate.pt
```

Use **Save & Run All**. Internet **on** (to pull `yolo26n.pt`). Download
`fall-yolo26n-v2-candidate.pt` + `.report.json` when done.

Do **not** point `--data` at `/kaggle/input/...` — that re-reads the slow disk
every epoch.

## Gates

| Gate | Meaning | Default |
|---|---|---|
| G1 | val mAP50 | ≥ 0.80 |
| G2 | fallen (cls 0) recall | ≥ 0.70 |
| G3 | fallen FPR on sitting/standing-only val images | ≤ 0.05 |

Weights are copied **before** gates. A gate fail does not delete the candidate.

## After Kaggle (this PC)

Raw detector sanity check (optional):

```bash
python backend/scripts/fall/compare_fall_models.py \
  --old backend/models/fall/best.pt \
  --new backend/models/fall/fall-yolo26n-v2-candidate.pt \
  --device cpu
```

**Ship gate** is pose-on only:

```bash
python backend/scripts/fall/compare_fall_pose.py --device cpu
```

Fallen class id is **0** on both live and V2. See **Finalize plan** above for
Plan A / Plan B.
