"""Isolated YOLOv8 inference worker executed by the dedicated ML virtual environment.

Kept separate from backend/.venv (Python 3.14) so PyTorch and Ultralytics run cleanly
inside research/.venv-ml (Python 3.11 + CUDA/CPU) without touching backend dependencies.
Supports both single-shot (--image) and persistent warm worker (--serve) modes.
"""

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict

os.environ.setdefault(
    "YOLO_CONFIG_DIR",
    str((Path(tempfile.gettempdir()) / "forestvigil_yolo_cfg").resolve()),
)


def _predict_one(model: Any, weights_name: str, image_path: Path, conf: float) -> Dict[str, Any]:
    if not image_path.is_file():
        return {"ok": False, "error_code": "image_missing", "error": f"Image not found: {image_path}"}

    try:
        results = model.predict(
            source=str(image_path),
            conf=float(conf),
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
                    if conf_val < float(conf):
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
        return {
            "ok": True,
            "weights_name": weights_name,
            "conf_threshold": float(conf),
            "inference_ms": inference_ms,
            "detections": detections,
        }
    except Exception as exc:
        return {"ok": False, "error_code": "inference_error", "error": str(exc)}


def _serve_loop(model: Any, weights_name: str) -> int:
    print(json.dumps({"ok": True, "ready": True, "weights_name": weights_name}), flush=True)
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError as exc:
            print(json.dumps({"ok": False, "error_code": "bad_request", "error": str(exc)}), flush=True)
            continue
        if req.get("cmd") == "shutdown":
            print(json.dumps({"ok": True, "shutdown": True}), flush=True)
            return 0
        image_path = Path(str(req.get("image", "")))
        conf = float(req.get("conf", 0.40))
        resp = _predict_one(model, weights_name, image_path, conf)
        print(json.dumps(resp), flush=True)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="ForestVigil isolated YOLOv8 wildlife inference worker")
    parser.add_argument("--weights", required=True, help="Path to trained YOLOv8 .pt weights")
    parser.add_argument("--image", required=False, help="Path to validated image file (single-shot mode)")
    parser.add_argument("--conf", type=float, default=0.40, help="Confidence threshold (0-1)")
    parser.add_argument("--serve", action="store_true", help="Run persistent JSON-lines stdin/stdout server")
    args = parser.parse_args()

    weights_path = Path(args.weights)
    if not weights_path.is_file():
        print(json.dumps({"ok": False, "error_code": "weights_missing", "error": f"Weights not found: {weights_path}"}), flush=True)
        return 2

    if not args.serve and not args.image:
        print(json.dumps({"ok": False, "error_code": "image_missing", "error": "Either --image or --serve is required."}), flush=True)
        return 3

    try:
        from ultralytics import YOLO
    except Exception as exc:
        print(json.dumps({"ok": False, "error_code": "ultralytics_unavailable", "error": str(exc)}), flush=True)
        return 4

    try:
        model = YOLO(str(weights_path))
    except Exception as exc:
        print(json.dumps({"ok": False, "error_code": "model_load_error", "error": str(exc)}), flush=True)
        return 5

    if args.serve:
        return _serve_loop(model, weights_path.name)

    resp = _predict_one(model, weights_path.name, Path(args.image), float(args.conf))
    print(json.dumps(resp), flush=True)
    return 0 if resp.get("ok") else 5


if __name__ == "__main__":
    sys.exit(main())
