"""Isolated YOLOv8 inference worker executed by the dedicated ML virtual environment.

Kept separate from backend/.venv (Python 3.14) so PyTorch and Ultralytics run cleanly
inside research/.venv-ml (Python 3.11 + CUDA/CPU) without touching backend dependencies.
"""

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault(
    "YOLO_CONFIG_DIR",
    str((Path(tempfile.gettempdir()) / "forestvigil_yolo_cfg").resolve()),
)


def main() -> int:
    parser = argparse.ArgumentParser(description="ForestVigil isolated YOLOv8 wildlife inference worker")
    parser.add_argument("--weights", required=True, help="Path to trained YOLOv8 .pt weights")
    parser.add_argument("--image", required=True, help="Path to validated image file")
    parser.add_argument("--conf", type=float, default=0.40, help="Confidence threshold (0-1)")
    args = parser.parse_args()

    weights_path = Path(args.weights)
    image_path = Path(args.image)
    if not weights_path.is_file():
        print(json.dumps({"ok": False, "error_code": "weights_missing", "error": f"Weights not found: {weights_path}"}))
        return 2
    if not image_path.is_file():
        print(json.dumps({"ok": False, "error_code": "image_missing", "error": f"Image not found: {image_path}"}))
        return 3

    try:
        from ultralytics import YOLO
    except Exception as exc:
        print(json.dumps({"ok": False, "error_code": "ultralytics_unavailable", "error": str(exc)}))
        return 4

    try:
        model = YOLO(str(weights_path))
        results = model.predict(
            source=str(image_path),
            conf=float(args.conf),
            imgsz=640,
            verbose=False,
        )
        detections = []
        inference_ms = None
        if results:
            res0 = results[0]
            speed = getattr(res0, "speed", None) or {}
            if "inference" in speed:
                inference_ms = round(float(speed["inference"]), 2)
            names = getattr(res0, "names", {}) or {}
            boxes = getattr(res0, "boxes", None)
            if boxes is not None:
                for box in boxes:
                    cls_idx = int(box.cls[0].item()) if hasattr(box.cls[0], "item") else int(box.cls[0])
                    conf_val = float(box.conf[0].item()) if hasattr(box.conf[0], "item") else float(box.conf[0])
                    if conf_val < float(args.conf):
                        continue
                    xyxy_raw = box.xyxy[0].tolist() if hasattr(box.xyxy[0], "tolist") else list(box.xyxy[0])
                    raw_label = str(names.get(cls_idx, cls_idx)) if isinstance(names, dict) else str(names[cls_idx])
                    detections.append(
                        {
                            "class_id": cls_idx,
                            "raw_label": raw_label,
                            "confidence": round(conf_val, 4),
                            "bbox_xyxy": [round(float(v), 1) for v in xyxy_raw[:4]],
                        }
                    )
        print(
            json.dumps(
                {
                    "ok": True,
                    "weights_name": weights_path.name,
                    "conf_threshold": float(args.conf),
                    "inference_ms": inference_ms,
                    "detections": detections,
                }
            )
        )
        return 0
    except Exception as exc:
        print(json.dumps({"ok": False, "error_code": "inference_error", "error": str(exc)}))
        return 5


if __name__ == "__main__":
    sys.exit(main())
