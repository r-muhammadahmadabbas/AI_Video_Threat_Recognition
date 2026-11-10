# Hard-negative review loop

Fast path: upload → auto-dump alert frames → keyboard mark → fine-tune later.

## 1. Collect

Upload a video as usual (`/detect`). Every new rule event also writes:

```
data/review/inbox/<source>_<t>_<rule>_00.jpg
data/review/inbox/<source>_<t>_<rule>_00.json
```

## 2. Mark (you)

```bash
python backend/scripts/review/review_inbox.py
```

Frames are **fit to ~70% of your screen** for review (source JPGs on disk stay full size). Override with `--max-width` / `--max-height` if needed.

| Key | Meaning | Goes to |
|-----|---------|---------|
| `n` | False alarm (dog, bag, phone…) | `data/review/negatives/` + empty `.txt` |
| `y` | Real alert | `data/review/positives/` |
| `s` | Skip | `data/review/skipped/` |
| `q` | Quit | — |

## 3. Train later

`negatives/` images with empty YOLO labels are background hard-negatives. Merge them into the next fall/weapon fine-tune the same way as other YOLO folders.
