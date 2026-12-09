from pathlib import Path
from typing import Any, Dict, List, Optional

import cv2

from app.core.config import ML_MODELS_DIR, resolve_project_path, settings
from app.ml.base import BaseDetectionModel, ModelPredictionResult
from app.ml.isolated_worker import PersistentWorkerClient, isolated_ml_python_available

WORKER_SCRIPT = Path(__file__).resolve().with_name("worker.py")
_WORKER = PersistentWorkerClient(WORKER_SCRIPT)
POTENTIAL_DETECTION_STATUS = "Potential AI Detection — Pending Officer Verification"


class FireDetectionModel(BaseDetectionModel):
    category = "FOREST_FIRE"
    model_name = "YOLOv8n Forest Fire & Smoke Detector"
    weights_filename = "fire_yolov8.pt"
    architecture_summary = "YOLOv8n (smoke & fire) trained on D-Fire, paired with NASA FIRMS thermal cross-check"

    @property
    def weights_path(self) -> Path:
        configured = resolve_project_path(settings.FIRE_YOLO_WEIGHTS_PATH)
        if configured is not None:
            return configured
        return ML_MODELS_DIR / self.weights_filename

    def is_configured(self) -> bool:
        wp = self.weights_path
        return bool(wp.exists() and wp.is_file() and isolated_ml_python_available(WORKER_SCRIPT))

    @staticmethod
    def _render_boxes(image_path: Path, output_path: Path, detections: List[Dict[str, Any]]) -> bool:
        img = cv2.imread(str(image_path))
        if img is None:
            return False
        for det in detections:
            x1, y1, x2, y2 = [int(round(v)) for v in det["bbox_xyxy"]]
            is_fire = det["raw_label"].lower() == "fire"
            color = (45, 85, 245) if is_fire else (115, 130, 145)
            text = f"{det['raw_label'].upper()} {det['confidence'] * 100:.1f}%"
            cv2.rectangle(img, (x1, y1), (x2, y2), color, 2)
            cv2.rectangle(img, (x1, max(0, y1 - 22)), (x1 + len(text) * 8 + 10, max(22, y1)), color, -1)
            cv2.putText(img, text, (x1 + 5, max(16, y1 - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        return bool(cv2.imwrite(str(output_path), img))

    def _run_configured_inference(
        self,
        image_path: Path,
        cv_info: Dict[str, Any],
        extra: Dict[str, Any],
    ) -> ModelPredictionResult:
        raw_conf = extra.get("conf_threshold")
        conf_threshold = float(raw_conf) if raw_conf is not None else float(settings.FIRE_CONFIDENCE_THRESHOLD)

        resp, worker_err = _WORKER.request(
            weights_path=self.weights_path,
            payload={"image": str(image_path), "conf": conf_threshold},
        )
        if worker_err is not None or resp is None or not resp.get("ok"):
            err_detail = worker_err or (resp or {}).get("error") or "isolated fire worker error"
            return ModelPredictionResult(
                status="model_not_configured",
                category=self.category,
                model_name=self.model_name,
                model_configured=False,
                prediction=None,
                confidence_score=None,
                message=f"Fire model execution failed ({err_detail}); no predictions generated.",
                processing_info={**cv_info, "model_status": "MODEL_RUNTIME_ERROR", "detections": []},
            )

        detections = [
            {
                "class_id": d.get("class_id"),
                "raw_label": str(d.get("raw_label", "")),
                "confidence": float(d["confidence"]),
                "bbox_xyxy": list(d.get("bbox_xyxy", [0, 0, 0, 0])),
            }
            for d in resp.get("detections", [])
            if float(d.get("confidence", 0.0)) >= conf_threshold
        ]
        top_det = max(detections, key=lambda d: d["confidence"], default=None)
        ann_path_raw: Optional[str] = extra.get("annotated_output_path")
        annotated_saved = False
        if ann_path_raw and detections:
            annotated_saved = self._render_boxes(image_path, Path(ann_path_raw), detections)

        smoke_count = sum(1 for d in detections if d["raw_label"].lower() == "smoke")
        fire_count = sum(1 for d in detections if d["raw_label"].lower() == "fire")

        msg = (
            f"{POTENTIAL_DETECTION_STATUS}. YOLOv8n detected {fire_count} fire and {smoke_count} smoke box(es) "
            f">= {conf_threshold:.2f} confidence; officer verification required."
            if detections
            else f"{POTENTIAL_DETECTION_STATUS}. YOLOv8n ran with threshold {conf_threshold:.2f} and found 0 fire/smoke boxes."
        )

        return ModelPredictionResult(
            status="INFERENCE_COMPLETED",
            category=self.category,
            model_name=self.model_name,
            model_configured=True,
            prediction="forest_fire" if detections else None,
            confidence_score=round(float(top_det["confidence"]), 4) if top_det else None,
            message=msg,
            processing_info={
                **cv_info,
                "model_status": "INFERENCE_COMPLETED",
                "verification_status": POTENTIAL_DETECTION_STATUS,
                "confidence_threshold": conf_threshold,
                "model_checkpoint": self.weights_path.name,
                "inference_ms": resp.get("inference_ms"),
                "detections": detections,
                "fire_boxes": fire_count,
                "smoke_boxes": smoke_count,
                "annotated_saved": annotated_saved,
            },
        )
