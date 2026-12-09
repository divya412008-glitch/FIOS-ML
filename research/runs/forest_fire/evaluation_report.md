# Forest Fire & Smoke Detection – Evaluation Report

- **Dataset:** `Stevebirth/fire-ulm-dfire` (D-Fire CC0-1.0)
- **Subset Splits:** `1,200` train / `250` val / `300` held-out test (`0` SHA-256 overlap)
- **Architecture:** `YOLOv8n` (`imgsz=640`, `batch=8`, `AMP=True`, `seed=42`)
- **Duration:** `4682.6s`
- **Best Validation:** Precision `0.6534`, Recall `0.6233`, mAP50 `0.6543`, mAP50-95 `0.3431`
- **Held-Out Test (`300` images):** Precision `0.6216`, Recall `0.6069`, mAP50 `0.6276`, mAP50-95 `0.3148`
- **Per-Class Test Metrics:** `{"smoke": {"precision": 0.6547, "recall": 0.6145, "mAP50": 0.6605, "mAP50-95": 0.3295}, "fire": {"precision": 0.5886, "recall": 0.5993, "mAP50": 0.5948, "mAP50-95": 0.3001}}`
- **Checkpoint:** `research/runs/forest_fire/weights/best.pt`
