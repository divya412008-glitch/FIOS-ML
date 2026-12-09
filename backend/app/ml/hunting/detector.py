from pathlib import Path
from typing import Any, Dict

from app.ml.base import BaseDetectionModel, ModelPredictionResult


class HuntingActivityModel(BaseDetectionModel):
    category = "ANIMAL_HUNTING"
    model_name = "Camera-Trap Human / Weapon / Intrusion Detector"
    weights_filename = "hunting_yolov8.pt"
    architecture_summary = "Future computer-vision intrusion detector fused with acoustic/PIR sensor logs"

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
            message="Trained hunting/intrusion weights found; attach Ultralytics runtime in Phase 4.",
            processing_info=cv_info,
        )
