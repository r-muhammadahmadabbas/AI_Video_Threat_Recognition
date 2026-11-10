# Violence / fight open-source model

**Active:** `backend/models/violence/violence-opensource-yolov8s.pt`

Source: [Musawer14/fight_detection_yolov8](https://huggingface.co/Musawer14/fight_detection_yolov8)
([GitHub](https://github.com/Musawer1214/Fight-Violence-detection-yolov8)) — YOLOv8-small, MIT.

Classes: `0=non_violence`, `1=violence`.

## Env

```env
MODEL_VIOLENCE_DETECTION_ENABLED=true
MODEL_VIOLENCE_CONFIDENCE=0.55
MODEL_VIOLENCE_MODEL_PATH=./models/violence/violence-opensource-yolov8s.pt
```

Restart the API after changing. Temporal fight smoothing still comes from `FightConfig` / upload pipeline; this path only swaps the per-frame YOLO.

## Previous weight

In-house `models/violence/best.pt` is kept on disk for rollback:

```env
MODEL_VIOLENCE_MODEL_PATH=./models/violence/best.pt
MODEL_VIOLENCE_CONFIDENCE=0.80
```

## Notes

- Single-frame YOLO fight models still FP on hugs/sports; raise confidence or rely on existing streak/smoothing if needed.
- For a larger accuracy jump later, consider an X3D-M RWF clip classifier (different runner, not a drop-in `.pt`).
