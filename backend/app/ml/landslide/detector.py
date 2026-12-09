from pathlib import Path
from typing import Any, Dict

from app.ml.base import BaseDetectionModel, ModelPredictionResult


class LandslideDetectionModel(BaseDetectionModel):
    category = "LANDSLIDE"
    model_name = "U-Net / Random Forest Landslide Detector"
    weights_filename = "landslide_unet.pth"
    architecture_summary = "PyTorch U-Net segmentation & Random Forest terrain feature classifier"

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
            message="Trained landslide weights found; attach PyTorch runtime in Phase 3.",
            processing_info=cv_info,
        )
