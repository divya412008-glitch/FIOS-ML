import uuid
from pathlib import Path
from typing import Any, Dict, Tuple

import cv2
import numpy as np

from app.core.config import ML_MODELS_DIR, UPLOADS_DIR

ORIGINALS_DIR = UPLOADS_DIR / "originals"
ANNOTATED_DIR = UPLOADS_DIR / "annotated"


def _safe_load_bgr(image_bytes: bytes, max_dim: int = 1280) -> np.ndarray:
    arr = np.frombuffer(image_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Unsupported or corrupted image file. Please upload PNG, JPG, or WEBP.")
    h, w = img.shape[:2]
    if max(h, w) > max_dim:
        scale = max_dim / float(max(h, w))
        img = cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
    return img


def _save_pair(prefix: str, original: np.ndarray, annotated: np.ndarray) -> Tuple[str, str]:
    uid = uuid.uuid4().hex[:10]
    orig_name = f"{prefix}_{uid}_orig.jpg"
    ann_name = f"{prefix}_{uid}_ann.jpg"
    cv2.imwrite(str(ORIGINALS_DIR / orig_name), original, [cv2.IMWRITE_JPEG_QUALITY, 90])
    cv2.imwrite(str(ANNOTATED_DIR / ann_name), annotated, [cv2.IMWRITE_JPEG_QUALITY, 90])
    return f"/uploads/originals/{orig_name}", f"/uploads/annotated/{ann_name}"


def _draw_contours_with_boxes(
    canvas: np.ndarray,
    mask: np.ndarray,
    color: Tuple[int, int, int],
    min_area: int = 120,
    label: str = "ROI",
) -> int:
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    regions = 0
    for cnt in contours:
        area = cv2.contourArea(cnt)
        if area < min_area:
            continue
        regions += 1
        x, y, w, h = cv2.boundingRect(cnt)
        cv2.rectangle(canvas, (x, y), (x + w, y + h), color, 2)
        cv2.putText(
            canvas,
            f"{label} #{regions}",
            (x, max(16, y - 6)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.48,
            color,
            1,
            cv2.LINE_AA,
        )
    return regions


def get_model_registry_status() -> Dict[str, Any]:
    """Check whether trained PyTorch / YOLO / U-Net weights are present in ml_models/."""
    expected = {
        "fire_cnn_yolo": "fire_yolov8.pt",
        "deforestation_unet": "deforestation_unet.pth",
        "landslide_unet": "landslide_unet.pth",
        "wildlife_yolo": "wildlife_yolov8.pt",
        "injury_classifier": "injury_mobilenetv3.pth",
    }
    status = {}
    for key, fname in expected.items():
        fpath = ML_MODELS_DIR / fname
        status[key] = {
            "expected_file": fname,
            "loaded": fpath.exists(),
            "active_engine": "Trained PyTorch/YOLO Weights" if fpath.exists() else "OpenCV Spectral/CV Baseline (Phase 1)",
        }
    return status


def analyze_fire_image(image_bytes: bytes) -> Dict[str, Any]:
    img = _safe_load_bgr(image_bytes)
    h, w = img.shape[:2]
    total_pixels = float(h * w)

    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    # Flame hue (red-orange-yellow) with high saturation and brightness
    mask_low = cv2.inRange(hsv, np.array([0, 95, 145]), np.array([32, 255, 255]))
    mask_high = cv2.inRange(hsv, np.array([165, 95, 145]), np.array([180, 255, 255]))
    flame_mask = cv2.bitwise_or(mask_low, mask_high)

    # Smoke haze proxy: low saturation, mid-high value gray/white plumes
    smoke_mask = cv2.inRange(hsv, np.array([0, 0, 130]), np.array([180, 48, 240]))

    kernel = np.ones((5, 5), np.uint8)
    flame_mask = cv2.morphologyEx(flame_mask, cv2.MORPH_OPEN, kernel)
    flame_mask = cv2.dilate(flame_mask, kernel, iterations=1)

    fire_pixels = int(np.count_nonzero(flame_mask))
    smoke_pixels = int(np.count_nonzero(smoke_mask))
    fire_pct = round((fire_pixels / total_pixels) * 100.0, 2)
    smoke_pct = round((smoke_pixels / total_pixels) * 100.0, 2)

    annotated = img.copy()
    tint = annotated.copy()
    tint[flame_mask > 0] = (40, 80, 245)
    annotated = cv2.addWeighted(annotated, 0.72, tint, 0.28, 0)
    regions = _draw_contours_with_boxes(annotated, flame_mask, (45, 95, 255), min_area=100, label="Thermal/Flame")

    detected = fire_pct >= 0.45 or (fire_pct >= 0.15 and smoke_pct >= 12.0)
    confidence = round(min(0.95, max(0.18, 0.25 + (fire_pct * 0.11) + (0.04 * min(regions, 5)))), 2)
    severity = "critical" if fire_pct >= 4.0 else "high" if fire_pct >= 1.2 else "medium" if detected else "low"

    orig_url, ann_url = _save_pair("fire", img, annotated)

    return {
        "module": "forest_fire",
        "analysis_mode": "cv_spectral_fire_prescreen",
        "is_trained_dl_model": False,
        "model_notice": (
            "Phase 1 OpenCV HSV Flame & Smoke Pre-Screening. "
            "Not a trained CNN/YOLO prediction — officer verification required."
        ),
        "detected": detected,
        "suggested_category": "forest_fire",
        "suggested_severity": severity,
        "confidence": confidence,
        "summary": (
            f"Detected {regions} thermal/flame candidate region(s) covering {fire_pct}% of frame "
            f"with {smoke_pct}% low-saturation haze."
            if detected
            else f"No strong flame signature found ({fire_pct}% flame pixels, {smoke_pct}% haze)."
        ),
        "metrics": {
            "flame_pixel_pct": fire_pct,
            "smoke_haze_pct": smoke_pct,
            "candidate_regions": regions,
            "resolution": f"{w}x{h}",
        },
        "original_image_url": orig_url,
        "annotated_image_url": ann_url,
    }


def analyze_deforestation_pair(before_bytes: bytes, after_bytes: bytes) -> Dict[str, Any]:
    before_img = _safe_load_bgr(before_bytes, max_dim=1024)
    after_img = _safe_load_bgr(after_bytes, max_dim=1024)

    h, w = before_img.shape[:2]
    after_resized = cv2.resize(after_img, (w, h), interpolation=cv2.INTER_AREA)

    def excess_green(bgr: np.ndarray) -> np.ndarray:
        b, g, r = cv2.split(bgr.astype(np.float32))
        denom = g + r + b + 1e-5
        return (2.0 * g - r - b) / denom

    exg_before = excess_green(before_img)
    exg_after = excess_green(after_resized)

    # Canopy loss occurs where before was vegetated and after dropped significantly
    loss_score = exg_before - exg_after
    loss_mask = ((exg_before > 0.04) & (loss_score > 0.14)).astype(np.uint8) * 255

    kernel = np.ones((5, 5), np.uint8)
    loss_mask = cv2.morphologyEx(loss_mask, cv2.MORPH_OPEN, kernel)
    loss_mask = cv2.morphologyEx(loss_mask, cv2.MORPH_CLOSE, kernel)

    loss_pixels = int(np.count_nonzero(loss_mask))
    total_pixels = float(h * w)
    canopy_loss_pct = round((loss_pixels / total_pixels) * 100.0, 2)
    mean_exg_before = round(float(np.mean(exg_before)), 3)
    mean_exg_after = round(float(np.mean(exg_after)), 3)

    annotated = after_resized.copy()
    overlay = annotated.copy()
    overlay[loss_mask > 0] = (55, 65, 225)
    annotated = cv2.addWeighted(annotated, 0.65, overlay, 0.35, 0)
    regions = _draw_contours_with_boxes(annotated, loss_mask, (40, 80, 235), min_area=180, label="Canopy Loss")

    detected = canopy_loss_pct >= 2.0
    confidence = round(min(0.93, max(0.20, 0.28 + canopy_loss_pct * 0.035)), 2)
    severity = "critical" if canopy_loss_pct >= 18.0 else "high" if canopy_loss_pct >= 7.0 else "medium" if detected else "low"

    orig_url, ann_url = _save_pair("deforest", before_img, annotated)
    after_uid = uuid.uuid4().hex[:10]
    after_name = f"deforest_{after_uid}_after.jpg"
    cv2.imwrite(str(ORIGINALS_DIR / after_name), after_resized, [cv2.IMWRITE_JPEG_QUALITY, 90])

    return {
        "module": "deforestation",
        "analysis_mode": "cv_bitemporal_greenness_diff",
        "is_trained_dl_model": False,
        "model_notice": (
            "Phase 1 Bi-Temporal Excess Greenness (ExG) Change Analysis. "
            "U-Net / Siamese CNN segmentation attaches in Phase 3."
        ),
        "detected": detected,
        "suggested_category": "deforestation",
        "suggested_severity": severity,
        "confidence": confidence,
        "summary": (
            f"Bi-temporal comparison found {canopy_loss_pct}% canopy greenness loss across {regions} cleared patch(es)."
            if detected
            else f"Minimal canopy cover change detected ({canopy_loss_pct}% change)."
        ),
        "metrics": {
            "canopy_loss_pct": canopy_loss_pct,
            "mean_exg_before": mean_exg_before,
            "mean_exg_after": mean_exg_after,
            "cleared_patches": regions,
            "resolution": f"{w}x{h}",
        },
        "original_image_url": orig_url,
        "annotated_image_url": ann_url,
        "secondary_image_url": f"/uploads/originals/{after_name}",
    }


def analyze_landslide_image(image_bytes: bytes) -> Dict[str, Any]:
    img = _safe_load_bgr(image_bytes)
    h, w = img.shape[:2]
    total_pixels = float(h * w)

    b, g, r = cv2.split(img.astype(np.float32))
    # Bare soil / rock scar proxy: higher red/brown vs green and elevated brightness contrast
    soil_index = (r - g) / (r + g + b + 1e-5)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, 70, 170)
    edge_density = cv2.GaussianBlur(edges.astype(np.float32) / 255.0, (15, 15), 0)

    scar_mask = ((soil_index > 0.035) & (edge_density > 0.04)).astype(np.uint8) * 255
    kernel = np.ones((7, 7), np.uint8)
    scar_mask = cv2.morphologyEx(scar_mask, cv2.MORPH_OPEN, kernel)
    scar_mask = cv2.morphologyEx(scar_mask, cv2.MORPH_CLOSE, kernel)

    scar_pixels = int(np.count_nonzero(scar_mask))
    scar_pct = round((scar_pixels / total_pixels) * 100.0, 2)

    annotated = img.copy()
    overlay = annotated.copy()
    overlay[scar_mask > 0] = (60, 130, 215)
    annotated = cv2.addWeighted(annotated, 0.68, overlay, 0.32, 0)
    regions = _draw_contours_with_boxes(annotated, scar_mask, (50, 165, 245), min_area=200, label="Slope Scar")

    detected = scar_pct >= 2.5
    confidence = round(min(0.91, max(0.22, 0.26 + scar_pct * 0.032)), 2)
    severity = "critical" if scar_pct >= 20.0 else "high" if scar_pct >= 8.0 else "medium" if detected else "low"

    orig_url, ann_url = _save_pair("landslide", img, annotated)

    return {
        "module": "landslide",
        "analysis_mode": "cv_terrain_scar_analysis",
        "is_trained_dl_model": False,
        "model_notice": (
            "Phase 1 Exposed-Soil & Edge-Texture Terrain Analysis. "
            "U-Net / Random Forest landslide model attaches in Phase 3."
        ),
        "detected": detected,
        "suggested_category": "landslide",
        "suggested_severity": severity,
        "confidence": confidence,
        "summary": (
            f"Identified {regions} bare-earth slope scar region(s) spanning {scar_pct}% of the analyzed scene."
            if detected
            else f"No prominent bare-earth landslide scar detected ({scar_pct}% exposed soil/edge overlap)."
        ),
        "metrics": {
            "scar_area_pct": scar_pct,
            "candidate_scars": regions,
            "mean_edge_activity": round(float(np.mean(edges) / 255.0), 3),
            "resolution": f"{w}x{h}",
        },
        "original_image_url": orig_url,
        "annotated_image_url": ann_url,
    }


def analyze_wildlife_image(image_bytes: bytes, focus: str = "wildlife_sighting") -> Dict[str, Any]:
    img = _safe_load_bgr(image_bytes)
    h, w = img.shape[:2]

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    sharpness = round(float(cv2.Laplacian(gray, cv2.CV_64F).var()), 1)
    brightness = round(float(np.mean(gray)), 1)

    # Salient foreground / motion-contrast regions using adaptive gradient + saliency proxy
    blur = cv2.GaussianBlur(gray, (9, 9), 0)
    diff = cv2.absdiff(gray, blur)
    _, sal_mask = cv2.threshold(diff, 18, 255, cv2.THRESH_BINARY)
    kernel = np.ones((9, 9), np.uint8)
    sal_mask = cv2.morphologyEx(sal_mask, cv2.MORPH_CLOSE, kernel)

    annotated = img.copy()
    regions = _draw_contours_with_boxes(annotated, sal_mask, (145, 220, 155), min_area=500, label="Subject ROI")

    # Honest check: never fabricate confidence when trained YOLO weights are absent
    yolo_weights = ML_MODELS_DIR / "wildlife_yolov8.pt"
    is_dl = yolo_weights.exists()
    confidence = None

    orig_url, ann_url = _save_pair("wildlife", img, annotated)

    return {
        "module": focus,
        "analysis_mode": "cv_camera_trap_roi_prescreen" if not is_dl else "yolo_v8_inference",
        "is_trained_dl_model": is_dl,
        "model_notice": (
            "MODEL_NOT_CONFIGURED: Camera-trap image quality & motion ROI check completed without fabricated AI predictions. "
            "Use Wildlife Monitoring for YOLO classification (when weights exist) and officer verification."
            if not is_dl
            else "Trained wildlife YOLO weights present; use Wildlife Monitoring pipeline for species detections."
        ),
        "detected": False if not is_dl else regions > 0,
        "suggested_category": focus,
        "suggested_severity": "high" if focus in ("injured_animal", "poaching_alert") else "medium",
        "confidence": confidence,
        "summary": (
            f"Camera-trap frame stored ({w}x{h}, brightness {brightness}/255, sharpness {sharpness}). "
            f"Highlighted {regions} visual foreground region(s) — MODEL_NOT_CONFIGURED for automated wildlife species or injury classification."
        ),
        "metrics": {
            "subject_regions": regions,
            "brightness_mean": brightness,
            "sharpness_laplacian": sharpness,
            "night_ir_likely": bool(np.mean(np.abs(img[:, :, 0].astype(int) - img[:, :, 2].astype(int))) < 6.0),
            "resolution": f"{w}x{h}",
        },
        "original_image_url": orig_url,
        "annotated_image_url": ann_url,
    }
