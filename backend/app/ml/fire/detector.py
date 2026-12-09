from pathlib import Path
from typing import Any, Dict

from app.ml.base import BaseDetectionModel, ModelPredictionResult


class FireDetectionModel(BaseDetectionModel):
    category = "FOREST_FIRE"
    model_name = "CNN / YOLOv8 Fire & Smoke Detector"
    weights_filename = "fire_yolov8.pt"
    architecture_summary = "YOLOv8 / PyTorch CNN paired with NASA FIRMS thermal hotspot cross-check"

    def _run_configured_inference(
        self,
        image_path: Path,
        cv_info: Dict[str, Any],
        extra: Dict[str, Any],
    ) -> ModelPredictionResult:
        return ModelPredictionResult(
            status="weights_present_loader_ready",
            category=self.category,
            model_name=self.model_name,
            model_configured=True,
            prediction=None,
            confidence_score=None,
            message="Trained fire weights found; attach PyTorch/Ultralytics runtime in Phase 3.",
            processing_info=cv_info,
        )
