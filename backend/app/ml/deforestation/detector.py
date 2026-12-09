from pathlib import Path
from typing import Any, Dict, Optional

from app.core.config import ML_MODELS_DIR, resolve_project_path, settings
from app.ml.base import BaseDetectionModel, ModelPredictionResult
from app.ml.isolated_worker import PersistentWorkerClient, isolated_ml_python_available

WORKER_SCRIPT = Path(__file__).resolve().with_name("worker.py")
_WORKER = PersistentWorkerClient(WORKER_SCRIPT)
POTENTIAL_DETECTION_STATUS = "Potential AI Detection — Pending Officer Verification"


class DeforestationDetectionModel(BaseDetectionModel):
    category = "DEFORESTATION"
    model_name = "ChangeUNet Bi-Temporal Canopy Change Detector"
    weights_filename = "deforestation_unet.pth"
    architecture_summary = "6-channel Before+After RGB ChangeUNet trained on Forest-Change (256x256)"

    @property
    def weights_path(self) -> Path:
        configured = resolve_project_path(settings.DEFORESTATION_UNET_WEIGHTS_PATH)
        if configured is not None:
            return configured
        return ML_MODELS_DIR / self.weights_filename

    def is_configured(self) -> bool:
        wp = self.weights_path
        return bool(wp.exists() and wp.is_file() and isolated_ml_python_available(WORKER_SCRIPT))

    def _run_configured_inference(
        self,
        image_path: Path,
        cv_info: Dict[str, Any],
        extra: Dict[str, Any],
    ) -> ModelPredictionResult:
        after_raw: Optional[str] = extra.get("after_image_path")
        if not after_raw or not Path(after_raw).is_file():
            return ModelPredictionResult(
                status="pair_required",
                category=self.category,
                model_name=self.model_name,
                model_configured=True,
                prediction=None,
                confidence_score=None,
                message=(
                    "ChangeUNet requires paired Before and After imagery; single-frame upload cannot run bi-temporal inference."
                ),
                processing_info={**cv_info, "model_status": "PAIR_REQUIRED"},
            )

        mask_out = extra.get("mask_output_path")
        threshold = float(extra.get("threshold", 0.50))
        resp, worker_err = _WORKER.request(
            weights_path=self.weights_path,
            payload={
                "before": str(image_path),
                "after": str(after_raw),
                "mask_out": str(mask_out) if mask_out else None,
                "threshold": threshold,
            },
        )
        if worker_err is not None or resp is None or not resp.get("ok"):
            err_detail = worker_err or (resp or {}).get("error") or "isolated deforestation worker error"
            return ModelPredictionResult(
                status="model_not_configured",
                category=self.category,
                model_name=self.model_name,
                model_configured=False,
                prediction=None,
                confidence_score=None,
                message=f"ChangeUNet execution failed ({err_detail}); no predictions generated.",
                processing_info={**cv_info, "model_status": "MODEL_RUNTIME_ERROR"},
            )

        loss_pct = float(resp["canopy_loss_pct"])
        detected = loss_pct >= 1.5
        conf = round(float(resp["max_prob"]), 4) if detected else None

        return ModelPredictionResult(
            status="INFERENCE_COMPLETED",
            category=self.category,
            model_name=self.model_name,
            model_configured=True,
            prediction="deforestation" if detected else None,
            confidence_score=conf,
            message=(
                f"{POTENTIAL_DETECTION_STATUS}. ChangeUNet segmented {loss_pct}% potential canopy loss "
                f"(256x256 bi-temporal pair; officer verification required)."
            ),
            processing_info={
                **cv_info,
                "model_status": "INFERENCE_COMPLETED",
                "verification_status": POTENTIAL_DETECTION_STATUS,
                "model_checkpoint": self.weights_path.name,
                "canopy_loss_pct": loss_pct,
                "mean_prob": resp["mean_prob"],
                "max_prob": resp["max_prob"],
                "inference_ms": resp.get("inference_ms"),
                "mask_output_path": mask_out,
            },
        )
