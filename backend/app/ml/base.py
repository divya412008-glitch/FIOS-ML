from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

import cv2
import numpy as np

from app.core.config import ML_MODELS_DIR


@dataclass
class ModelPredictionResult:
    status: str
    category: str
    model_name: str
    model_configured: bool
    prediction: Optional[str]
    confidence_score: Optional[float]
    message: str
    processing_info: Dict[str, Any]


class BaseDetectionModel:
    """Base interface for modular PyTorch / YOLO / U-Net / Random Forest forest detectors."""

    category: str = ""
    model_name: str = ""
    weights_filename: str = ""
    architecture_summary: str = ""

    @property
    def weights_path(self) -> Path:
        return ML_MODELS_DIR / self.weights_filename

    def is_configured(self) -> bool:
        return self.weights_path.exists() and self.weights_path.is_file()

    def preprocess_opencv(self, image_path: Path) -> Dict[str, Any]:
        img = cv2.imread(str(image_path))
        if img is None:
            raise ValueError(f"OpenCV could not read image at {image_path}")
        h, w = img.shape[:2]
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        sharpness = round(float(cv2.Laplacian(gray, cv2.CV_64F).var()), 2)
        mean_bgr = [round(float(v), 2) for v in np.mean(img, axis=(0, 1))]
        return {
            "width": w,
            "height": h,
            "channels": int(img.shape[2]) if img.ndim == 3 else 1,
            "sharpness_laplacian": sharpness,
            "mean_bgr": mean_bgr,
            "opencv_preprocessed": True,
        }

    def predict(self, image_path: Path, extra: Optional[Dict[str, Any]] = None) -> ModelPredictionResult:
        cv_info = self.preprocess_opencv(image_path)
        cv_info["architecture"] = self.architecture_summary
        cv_info["expected_weights_path"] = str(self.weights_path)

        if not self.is_configured():
            return ModelPredictionResult(
                status="model_not_configured",
                category=self.category,
                model_name=self.model_name,
                model_configured=False,
                prediction=None,
                confidence_score=None,
                message=(
                    f"{self.model_name} weights ({self.weights_filename}) are not configured yet. "
                    "Image was validated and preprocessed with OpenCV; no fake AI prediction was generated."
                ),
                processing_info=cv_info,
            )

        # Hook for Phase 3/4 trained PyTorch / YOLO inference when weights are placed in ml_models/
        return self._run_configured_inference(image_path, cv_info, extra or {})

    def _run_configured_inference(
        self,
        image_path: Path,
        cv_info: Dict[str, Any],
        extra: Dict[str, Any],
    ) -> ModelPredictionResult:
        raise NotImplementedError("Subclasses implement trained weight loading when Phase 3/4 begins.")
