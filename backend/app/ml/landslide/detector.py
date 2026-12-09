from pathlib import Path
from typing import Any, Dict, Optional

from app.core.config import ML_MODELS_DIR, resolve_project_path, settings
from app.ml.base import BaseDetectionModel, ModelPredictionResult
from app.ml.isolated_worker import PersistentWorkerClient, isolated_ml_python_available

WORKER_SCRIPT = Path(__file__).resolve().with_name("worker.py")
_WORKER = PersistentWorkerClient(WORKER_SCRIPT)
POTENTIAL_DETECTION_STATUS = "Potential AI Detection — Pending Officer Verification"


class LandslideDetectionModel(BaseDetectionModel):
    category = "LANDSLIDE"
    model_name = "LandslideUNet (14-Channel Sentinel-2 + DEM/Slope)"
    weights_filename = "landslide_unet.pth"
    architecture_summary = "14-channel U-Net trained on Sentinel-2 B1-B12 + ALOS PALSAR DEM/Slope (128x128)"

    @property
    def weights_path(self) -> Path:
        configured = resolve_project_path(settings.LANDSLIDE_UNET_WEIGHTS_PATH)
        if configured is not None:
            return configured
        return ML_MODELS_DIR / self.weights_filename

    @property
    def config_path(self) -> Path:
        configured = resolve_project_path(settings.LANDSLIDE_UNET_CONFIG_PATH)
        if configured is not None:
            return configured
        return self.weights_path.with_name("config.json")

    def is_configured(self) -> bool:
        wp = self.weights_path
        cp = self.config_path
        return bool(wp.exists() and wp.is_file() and cp.exists() and cp.is_file() and isolated_ml_python_available(WORKER_SCRIPT))

    def predict(self, image_path: Path, extra: Optional[Dict[str, Any]] = None) -> ModelPredictionResult:
        """Override predict so genuine 14-channel .h5/.npy patches bypass OpenCV 3-channel imread."""
        extra = extra or {}
        if not self.is_configured():
            return ModelPredictionResult(
                status="model_not_configured",
                category=self.category,
                model_name=self.model_name,
                model_configured=False,
                prediction=None,
                confidence_score=None,
                message="LandslideUNet weights, config.json, or isolated ML runtime unavailable.",
                processing_info={"model_status": "MODEL_NOT_CONFIGURED"},
            )

        if image_path.suffix.lower() not in {".h5", ".npy"}:
            return ModelPredictionResult(
                status="requires_14ch_multispectral",
                category=self.category,
                model_name=self.model_name,
                model_configured=True,
                prediction=None,
                confidence_score=None,
                message=(
                    "14-channel LandslideUNet requires genuine Sentinel-2 (12 bands) + DEM + Slope (.h5/.npy); "
                    "single RGB uploads cannot be processed without fabricating 11 missing channels."
                ),
                processing_info={"model_status": "REQUIRES_14CH_INPUT"},
            )

        return self._run_configured_inference(image_path, {}, extra)

    def _run_configured_inference(
        self,
        image_path: Path,
        cv_info: Dict[str, Any],
        extra: Dict[str, Any],
    ) -> ModelPredictionResult:
        mask_out = extra.get("mask_output_path")
        threshold = float(extra.get("threshold", 0.50))
        resp, worker_err = _WORKER.request(
            weights_path=self.weights_path,
            payload={
                "patch": str(image_path),
                "mask_out": str(mask_out) if mask_out else None,
                "threshold": threshold,
            },
            extra_args=["--config", str(self.config_path)],
        )
        if worker_err is not None or resp is None or not resp.get("ok"):
            err_detail = worker_err or (resp or {}).get("error") or "isolated landslide worker error"
            return ModelPredictionResult(
                status="model_not_configured",
                category=self.category,
                model_name=self.model_name,
                model_configured=False,
                prediction=None,
                confidence_score=None,
                message=f"LandslideUNet execution failed ({err_detail}); no predictions generated.",
                processing_info={**cv_info, "model_status": "MODEL_RUNTIME_ERROR"},
            )

        ls_pct = float(resp["landslide_pct"])
        detected = ls_pct >= 1.0
        conf = round(float(resp["max_prob"]), 4) if detected else None

        return ModelPredictionResult(
            status="INFERENCE_COMPLETED",
            category=self.category,
            model_name=self.model_name,
            model_configured=True,
            prediction="landslide" if detected else None,
            confidence_score=conf,
            message=(
                f"{POTENTIAL_DETECTION_STATUS}. 14-channel LandslideUNet segmented {ls_pct}% potential landslide area "
                f"(officer verification required)."
            ),
            processing_info={
                **cv_info,
                "model_status": "INFERENCE_COMPLETED",
                "verification_status": POTENTIAL_DETECTION_STATUS,
                "model_checkpoint": self.weights_path.name,
                "patch_shape": resp["patch_shape"],
                "mask_shape": resp["mask_shape"],
                "landslide_pct": ls_pct,
                "mean_prob": resp["mean_prob"],
                "max_prob": resp["max_prob"],
                "inference_ms": resp.get("inference_ms"),
                "mask_output_path": mask_out,
            },
        )
