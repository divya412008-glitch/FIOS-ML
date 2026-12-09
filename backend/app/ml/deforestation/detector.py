from pathlib import Path
from typing import Any, Dict

from app.ml.base import BaseDetectionModel, ModelPredictionResult


class DeforestationDetectionModel(BaseDetectionModel):
    category = "DEFORESTATION"
    model_name = "U-Net / Siamese CNN Canopy Change Detector"
    weights_filename = "deforestation_unet.pth"
    architecture_summary = "PyTorch U-Net & Siamese CNN for bi-temporal Sentinel-2 canopy comparison"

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
            message="Trained deforestation U-Net weights found; attach PyTorch runtime in Phase 3.",
            processing_info=cv_info,
        )
