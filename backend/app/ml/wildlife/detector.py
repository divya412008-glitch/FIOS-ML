import importlib.util
import json
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2

from app.core.config import ML_MODELS_DIR, resolve_project_path, settings
from app.ml.base import BaseDetectionModel, ModelPredictionResult

WORKER_SCRIPT = Path(__file__).resolve().with_name("worker.py")
POTENTIAL_DETECTION_STATUS = "Potential AI Detection — Pending Officer Verification"

PROTOTYPE_MODEL_CLASSES: List[str] = [
    "deer",
    "wild_boar",
    "asian_elephant",
    "leopard",
    "tiger",
]

PROTOTYPE_LIMITATIONS: List[str] = [
    "Research prototype model (expanded_600 YOLOv8n), not validated as a production-ready detector.",
    "Default confidence threshold (0.40) is configurable and is NOT a statistically calibrated probability threshold.",
    "Leopard training and test coverage are limited (20 total Asian images, 3 held-out test images).",
    "Deer recall is lower in dark, shadowed, or occluded camera-trap frames.",
    "Indian Gaur and Sloth Bear are not supported by this 5-class checkpoint.",
    "Object detection does not establish animal injury or infer hunting/poaching; Forest Officer verification is required.",
]

SUPPORTED_WILDLIFE_CATEGORIES: List[str] = [
    "elephant",
    "deer",
    "leopard",
    "tiger",
    "gaur",
    "wild_boar",
    "sloth_bear",
    "primate",
    "bird",
    "other_animal",
]

_WILDLIFE_SYNONYMS: Dict[str, str] = {
    "elephant": "elephant",
    "asian elephant": "elephant",
    "african elephant": "elephant",
    "elephas maximus": "elephant",
    "tusker": "elephant",
    "deer": "deer",
    "sambar": "deer",
    "sambar deer": "deer",
    "spotted deer": "deer",
    "chital": "deer",
    "barking deer": "deer",
    "muntjac": "deer",
    "leopard": "leopard",
    "indian leopard": "leopard",
    "panthera pardus": "leopard",
    "tiger": "tiger",
    "bengal tiger": "tiger",
    "panthera tigris": "tiger",
    "gaur": "gaur",
    "indian gaur": "gaur",
    "bison": "gaur",
    "wild boar": "wild_boar",
    "boar": "wild_boar",
    "pig": "wild_boar",
    "sloth bear": "sloth_bear",
    "bear": "sloth_bear",
    "monkey": "primate",
    "macaque": "primate",
    "langur": "primate",
    "primate": "primate",
    "bird": "bird",
    "peacock": "bird",
    "peafowl": "bird",
    "hornbill": "bird",
}

_HUMAN_OR_VEHICLE_LABELS = {
    "person",
    "human",
    "hunter",
    "man",
    "woman",
    "bicycle",
    "motorcycle",
    "car",
    "truck",
    "vehicle",
    "backpack",
}

_YOLO_CACHE: Dict[str, Tuple[float, Any]] = {}


def normalize_wildlife_label(raw_label: str) -> Tuple[str, str]:
    """
    Map a raw YOLO class label to a canonical role and category.
    Humans/vehicles are NEVER automatically labeled 'poacher' from image detections alone.
    """
    cleaned = (raw_label or "").strip().lower().replace("_", " ").replace("-", " ")
    if not cleaned:
        return "wildlife", "other_animal"
    if cleaned in _HUMAN_OR_VEHICLE_LABELS:
        return "human_presence", "human_presence"
    if cleaned in _WILDLIFE_SYNONYMS:
        return "wildlife", _WILDLIFE_SYNONYMS[cleaned]
    for key, cat in _WILDLIFE_SYNONYMS.items():
        if key in cleaned:
            return "wildlife", cat
    return "wildlife", "other_animal"


def _ultralytics_available() -> bool:
    return importlib.util.find_spec("ultralytics") is not None


def _isolated_ml_python_path() -> Optional[Path]:
    return resolve_project_path(settings.WILDLIFE_ML_PYTHON_PATH)


def _isolated_ml_python_available() -> bool:
    py_path = _isolated_ml_python_path()
    return bool(py_path is not None and py_path.exists() and py_path.is_file() and WORKER_SCRIPT.exists())


def _yolo_runtime_available() -> bool:
    return _ultralytics_available() or _isolated_ml_python_available()


def _format_detection(
    raw_label: str,
    confidence: float,
    bbox_xyxy: List[float],
    class_id: Optional[int] = None,
) -> Dict[str, Any]:
    role, canonical = normalize_wildlife_label(raw_label)
    entry: Dict[str, Any] = {
        "raw_label": raw_label,
        "detected_class": raw_label,
        "role": role,
        "category": canonical,
        "confidence": round(float(confidence), 4),
        "bbox_xyxy": [round(float(v), 1) for v in bbox_xyxy[:4]],
    }
    if class_id is not None:
        entry["class_id"] = int(class_id)
    return entry


def _load_yolo_model(weights_path: Path) -> Any:
    from ultralytics import YOLO

    key = str(weights_path.resolve())
    mtime = weights_path.stat().st_mtime
    cached = _YOLO_CACHE.get(key)
    if cached and cached[0] == mtime:
        return cached[1]
    model = YOLO(key)
    _YOLO_CACHE[key] = (mtime, model)
    return model


class WildlifeDetectionModel(BaseDetectionModel):
    category = "WILDLIFE_SIGHTING"
    model_name = "YOLOv8 Camera-Trap Wildlife Prototype Detector"
    weights_filename = "wildlife_yolov8.pt"
    architecture_summary = (
        "Research prototype YOLOv8n detector trained on strict-Asian camera traps "
        "(deer, wild_boar, asian_elephant, leopard, tiger)"
    )

    @property
    def weights_path(self) -> Path:
        configured = resolve_project_path(settings.WILDLIFE_YOLO_WEIGHTS_PATH)
        if configured is not None:
            return configured
        return ML_MODELS_DIR / self.weights_filename

    def runtime_mode(self) -> str:
        if _ultralytics_available():
            return "in_process_ultralytics"
        if _isolated_ml_python_available():
            return "isolated_ml_venv"
        return "unavailable"

    def is_configured(self) -> bool:
        wp = self.weights_path
        return bool(wp.exists() and wp.is_file() and _yolo_runtime_available())

    def _unconfigured_result(self, cv_info: Dict[str, Any], message: str) -> ModelPredictionResult:
        return ModelPredictionResult(
            status="model_not_configured",
            category=self.category,
            model_name=self.model_name,
            model_configured=False,
            prediction=None,
            confidence_score=None,
            message=message,
            processing_info={
                **cv_info,
                "model_status": "MODEL_NOT_CONFIGURED",
                "verification_status": POTENTIAL_DETECTION_STATUS,
                "detections": [],
                "supported_categories": SUPPORTED_WILDLIFE_CATEGORIES,
                "supported_prototype_classes": PROTOTYPE_MODEL_CLASSES,
                "prototype_limitations": PROTOTYPE_LIMITATIONS,
                "injury_claim_by_ai": False,
            },
        )

    def _run_isolated_worker(
        self, image_path: Path, conf_threshold: float
    ) -> Tuple[Optional[List[Dict[str, Any]]], Optional[float], Optional[str]]:
        py_path = _isolated_ml_python_path()
        if py_path is None or not py_path.is_file() or not WORKER_SCRIPT.exists():
            return None, None, "Isolated ML Python environment is unavailable."
        try:
            proc = subprocess.run(
                [
                    str(py_path),
                    str(WORKER_SCRIPT),
                    "--weights",
                    str(self.weights_path),
                    "--image",
                    str(image_path),
                    "--conf",
                    str(conf_threshold),
                ],
                capture_output=True,
                text=True,
                timeout=settings.WILDLIFE_DETECTION_TIMEOUT_SECONDS,
                check=False,
            )
        except subprocess.SubprocessError as exc:
            return None, None, f"Isolated ML worker execution failed: {exc}"

        stdout_lines = [ln.strip() for ln in (proc.stdout or "").splitlines() if ln.strip()]
        if proc.returncode != 0 or not stdout_lines:
            err_detail = stdout_lines[-1] if stdout_lines else (proc.stderr or f"exit code {proc.returncode}").strip()
            return None, None, f"Isolated ML worker returned an error: {err_detail}"

        try:
            payload = json.loads(stdout_lines[-1])
        except json.JSONDecodeError as exc:
            return None, None, f"Invalid JSON from isolated ML worker: {exc}"

        if not payload.get("ok"):
            return None, None, str(payload.get("error") or "Isolated ML worker reported failure.")

        detections = [
            _format_detection(
                str(item.get("raw_label", "")),
                float(item["confidence"]),
                list(item.get("bbox_xyxy", [0, 0, 0, 0])),
                class_id=item.get("class_id"),
            )
            for item in payload.get("detections", [])
        ]
        return detections, payload.get("inference_ms"), None

    def _run_configured_inference(
        self,
        image_path: Path,
        cv_info: Dict[str, Any],
        extra: Dict[str, Any],
    ) -> ModelPredictionResult:
        """
        Execute genuine YOLO inference ONLY when trained weights and runtime exist.
        Never fabricates species, injury states, coordinates, timestamps, or confidence scores.
        """
        raw_conf = extra.get("conf_threshold")
        conf_threshold = (
            float(raw_conf)
            if raw_conf is not None
            else float(settings.WILDLIFE_CONFIDENCE_THRESHOLD)
        )
        annotated_output_path: Optional[Path] = (
            Path(extra["annotated_output_path"]) if extra.get("annotated_output_path") else None
        )

        inference_ms: Optional[float] = None
        predictor = extra.get("yolo_predictor")
        if predictor is not None:
            raw_list = list(predictor(image_path, conf_threshold))
            detections = [
                _format_detection(
                    str(d.get("raw_label") or d.get("detected_class") or d.get("category") or ""),
                    float(d["confidence"]),
                    list(d.get("bbox_xyxy", [0, 0, 0, 0])),
                    class_id=d.get("class_id"),
                )
                for d in raw_list
                if float(d.get("confidence", 0.0)) >= conf_threshold
            ]
        elif _ultralytics_available():
            model = _load_yolo_model(self.weights_path)
            raw_results = model.predict(source=str(image_path), conf=conf_threshold, verbose=False)
            detections = [
                d
                for d in self._extract_ultralytics_detections(raw_results)
                if d["confidence"] >= conf_threshold
            ]
        elif _isolated_ml_python_available():
            if not self.weights_path.is_file():
                return self._unconfigured_result(
                    cv_info,
                    f"Model not configured: weights file '{self.weights_path.name}' not found; no predictions generated.",
                )
            worker_dets, inference_ms, err_msg = self._run_isolated_worker(image_path, conf_threshold)
            if err_msg is not None or worker_dets is None:
                return self._unconfigured_result(
                    cv_info,
                    f"Model not configured: {err_msg or 'isolated ML runtime unavailable'}; no predictions generated.",
                )
            detections = [d for d in worker_dets if d["confidence"] >= conf_threshold]
        else:
            return self._unconfigured_result(
                cv_info,
                (
                    f"Model not configured: weights ({self.weights_path.name}) present, "
                    "but neither in-process ultralytics nor isolated ML Python environment is available."
                ),
            )

        animal_detections = [d for d in detections if d["role"] == "wildlife"]
        human_detections = [d for d in detections if d["role"] == "human_presence"]

        top_animal = max(animal_detections, key=lambda d: d["confidence"], default=None)
        annotated_saved = False
        if annotated_output_path is not None and detections:
            annotated_saved = self._render_bounding_boxes(image_path, annotated_output_path, detections)

        notice_parts = [f"{POTENTIAL_DETECTION_STATUS}."]
        if top_animal:
            notice_parts.append(
                f"Prototype model detected {len(animal_detections)} candidate wildlife box(es) >= {conf_threshold:.2f} confidence; "
                f"top candidate '{top_animal['raw_label']}' (mapped category '{top_animal['category']}', "
                f"{round(top_animal['confidence'] * 100, 1)}% confidence)."
            )
        else:
            notice_parts.append(
                f"Prototype YOLO model ran with threshold {conf_threshold:.2f} and found 0 detections above threshold."
            )

        if human_detections:
            notice_parts.append(
                "Human/vehicle presence detected in frame — flagged neutrally for officer verification "
                "(image detections alone never infer poaching or hunting)."
            )

        notice_parts.append("Object detection does not establish injury or poaching; Forest Officer review is required.")

        return ModelPredictionResult(
            status="INFERENCE_COMPLETED",
            category=self.category,
            model_name=self.model_name,
            model_configured=True,
            prediction=top_animal["category"] if top_animal else None,
            confidence_score=round(float(top_animal["confidence"]), 4) if top_animal else None,
            message=" ".join(notice_parts),
            processing_info={
                **cv_info,
                "model_status": "INFERENCE_COMPLETED",
                "verification_status": POTENTIAL_DETECTION_STATUS,
                "confidence_threshold": conf_threshold,
                "model_checkpoint": self.weights_path.name,
                "runtime_mode": self.runtime_mode(),
                "inference_ms": inference_ms,
                "detections": detections,
                "animal_count": len(animal_detections),
                "human_presence_detected": len(human_detections) > 0,
                "annotated_saved": annotated_saved,
                "supported_categories": SUPPORTED_WILDLIFE_CATEGORIES,
                "supported_prototype_classes": PROTOTYPE_MODEL_CLASSES,
                "prototype_limitations": PROTOTYPE_LIMITATIONS,
                "injury_claim_by_ai": False,
            },
        )

    @staticmethod
    def _extract_ultralytics_detections(raw_results: Any) -> List[Dict[str, Any]]:
        detections: List[Dict[str, Any]] = []
        if not raw_results:
            return detections
        res0 = raw_results[0]
        names = getattr(res0, "names", {}) or {}
        boxes = getattr(res0, "boxes", None)
        if boxes is None:
            return detections
        for box in boxes:
            cls_idx = int(box.cls[0].item()) if hasattr(box.cls[0], "item") else int(box.cls[0])
            conf_val = float(box.conf[0].item()) if hasattr(box.conf[0], "item") else float(box.conf[0])
            xyxy_raw = box.xyxy[0].tolist() if hasattr(box.xyxy[0], "tolist") else list(box.xyxy[0])
            raw_label = str(names.get(cls_idx, cls_idx)) if isinstance(names, dict) else str(names[cls_idx])
            detections.append(_format_detection(raw_label, conf_val, xyxy_raw, class_id=cls_idx))
        return detections

    @staticmethod
    def _render_bounding_boxes(image_path: Path, output_path: Path, detections: List[Dict[str, Any]]) -> bool:
        img = cv2.imread(str(image_path))
        if img is None:
            return False
        for det in detections:
            x1, y1, x2, y2 = [int(round(v)) for v in det["bbox_xyxy"]]
            color = (70, 115, 215) if det["role"] == "human_presence" else (65, 165, 95)
            label_prefix = "Person (Review)" if det["role"] == "human_presence" else det["category"]
            text = f"{label_prefix} {det['confidence'] * 100:.1f}%"
            cv2.rectangle(img, (x1, y1), (x2, y2), color, 2)
            cv2.rectangle(img, (x1, max(0, y1 - 22)), (x1 + len(text) * 8 + 10, max(22, y1)), color, -1)
            cv2.putText(img, text, (x1 + 5, max(16, y1 - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        return bool(cv2.imwrite(str(output_path), img))


class InjuredAnimalModel(BaseDetectionModel):
    category = "INJURED_ANIMAL"
    model_name = "YOLOv8 + MobileNetV3 Injury Triage Classifier"
    weights_filename = "injury_mobilenetv3.pth"
    architecture_summary = "Two-stage YOLO subject crop + MobileNetV3 visible injury classifier (requires clinical training data)"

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
            message=(
                "Trained injury classifier weights detected, but automated diagnosis is disabled until veterinary runtime is verified. "
                "Do not claim injury solely from object detection."
            ),
            processing_info=cv_info,
        )
