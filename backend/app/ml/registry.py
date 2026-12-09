from pathlib import Path
from typing import Any, Dict, Optional

from app.ml.base import BaseDetectionModel, ModelPredictionResult
from app.ml.deforestation.detector import DeforestationDetectionModel
from app.ml.fire.detector import FireDetectionModel
from app.ml.hunting.detector import HuntingActivityModel
from app.ml.landslide.detector import LandslideDetectionModel
from app.ml.wildlife.detector import InjuredAnimalModel, WildlifeDetectionModel

MODEL_REGISTRY: Dict[str, BaseDetectionModel] = {
    "FOREST_FIRE": FireDetectionModel(),
    "DEFORESTATION": DeforestationDetectionModel(),
    "LANDSLIDE": LandslideDetectionModel(),
    "ANIMAL_HUNTING": HuntingActivityModel(),
    "INJURED_ANIMAL": InjuredAnimalModel(),
    "WILDLIFE_SIGHTING": WildlifeDetectionModel(),
}


def get_ml_registry_status() -> Dict[str, Any]:
    return {
        key: {
            "model_name": model.model_name,
            "expected_file": model.weights_filename,
            "configured": model.is_configured(),
            "architecture": model.architecture_summary,
        }
        for key, model in MODEL_REGISTRY.items()
    }


def analyze_with_configured_model(
    category_enum: str,
    image_path: Path,
    extra: Optional[Dict[str, Any]] = None,
) -> ModelPredictionResult:
    normalized = (category_enum or "").strip().upper()
    alias_map = {
        "POACHING_ALERT": "ANIMAL_HUNTING",
        "ANIMAL_DETECTION": "WILDLIFE_SIGHTING",
    }
    key = alias_map.get(normalized, normalized)
    if key not in MODEL_REGISTRY:
        raise ValueError(
            f"Unsupported detection category '{category_enum}'. Valid: {list(MODEL_REGISTRY.keys())}"
        )
    return MODEL_REGISTRY[key].predict(image_path, extra=extra)
