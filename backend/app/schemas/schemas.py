from datetime import datetime
import json
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator


CATEGORY_INPUT_MAP = {
    "forest_fire": "forest_fire",
    "deforestation": "deforestation",
    "landslide": "landslide",
    "animal_hunting": "poaching_alert",
    "poaching_alert": "poaching_alert",
    "injured_animal": "injured_animal",
    "wildlife_sighting": "wildlife_sighting",
    "animal_detection": "wildlife_sighting",
}

VALID_STATUSES = {"pending", "verified", "responding", "resolved", "rejected"}
VALID_SEVERITIES = {"low", "medium", "high", "critical"}


def normalize_category(value: str) -> str:
    key = (value or "").strip().lower()
    if key not in CATEGORY_INPUT_MAP:
        raise ValueError(
            f"Unsupported category '{value}'. Valid categories: FOREST_FIRE, DEFORESTATION, LANDSLIDE, ANIMAL_HUNTING, INJURED_ANIMAL, WILDLIFE_SIGHTING"
        )
    return CATEGORY_INPUT_MAP[key]


def normalize_status(value: str) -> str:
    key = (value or "").strip().lower()
    if key not in VALID_STATUSES:
        raise ValueError(f"Unsupported status '{value}'. Valid statuses: PENDING, VERIFIED, RESPONDING, RESOLVED, REJECTED")
    return key


def normalize_severity(value: str) -> str:
    key = (value or "").strip().lower()
    if key not in VALID_SEVERITIES:
        raise ValueError(f"Unsupported severity '{value}'. Valid severities: LOW, MEDIUM, HIGH, CRITICAL")
    return key


class UserLogin(BaseModel):
    email: str
    password: str


class UserRegister(BaseModel):
    email: EmailStr
    full_name: str = Field(..., min_length=2, max_length=150)
    badge_id: Optional[str] = Field(default=None, min_length=3, max_length=64)
    password: str = Field(..., min_length=6)
    division: str = "Nilambur North Forest Division"
    phone: str = "+91 94470 11223"
    role: str = "officer"


class UserProfileUpdate(BaseModel):
    full_name: Optional[str] = None
    division: Optional[str] = None
    phone: Optional[str] = None
    confidence_threshold: Optional[float] = Field(default=None, ge=0.1, le=0.99)
    email_alerts_enabled: Optional[bool] = None
    sms_alerts_enabled: Optional[bool] = None


class PasswordChangeRequest(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=6)


class UserOut(BaseModel):
    id: int
    email: str
    full_name: str
    badge_id: str
    role: str
    division: str
    phone: str
    is_active: bool
    confidence_threshold: float
    email_alerts_enabled: bool
    sms_alerts_enabled: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class ForestSectorCreate(BaseModel):
    code: str = Field(..., min_length=3, max_length=32)
    name: str = Field(..., min_length=3, max_length=150)
    division: str = Field(..., min_length=3, max_length=150)
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    area_sq_km: float = Field(..., gt=0)
    radius_km: float = Field(default=25.0, gt=1.0, le=200.0)


class ForestSectorUpdate(BaseModel):
    name: Optional[str] = None
    division: Optional[str] = None
    latitude: Optional[float] = Field(default=None, ge=-90.0, le=90.0)
    longitude: Optional[float] = Field(default=None, ge=-180.0, le=180.0)
    area_sq_km: Optional[float] = Field(default=None, gt=0)
    radius_km: Optional[float] = Field(default=None, gt=1.0, le=200.0)


class ForestSectorOut(BaseModel):
    id: int
    code: str
    name: str
    division: str
    latitude: float
    longitude: float
    area_sq_km: float
    radius_km: float = 25.0
    canopy_cover_pct: float
    ndvi_mean: float
    risk_level: str
    last_satellite_source: str
    last_satellite_pass: datetime
    next_expected_pass: datetime
    cloud_cover_pct: float
    imagery_status: str
    active_camera_traps: int
    active_sensors: int

    @field_validator("radius_km", mode="before")
    @classmethod
    def default_radius_if_null(cls, v: Any) -> float:
        return 25.0 if v is None else float(v)

    model_config = {"from_attributes": True}


class CameraTrapOut(BaseModel):
    id: int
    station_code: str
    name: str
    sector_id: Optional[int]
    latitude: float
    longitude: float
    status: str
    battery_pct: int
    last_trigger_at: datetime
    total_captures: int

    model_config = {"from_attributes": True}


class IncidentHistoryOut(BaseModel):
    id: int
    incident_id: int
    actor_id: Optional[int]
    updated_by: Optional[int]
    actor_name: str
    previous_status: Optional[str]
    new_status: str
    note: str
    remarks: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class IncidentCreate(BaseModel):
    title: str = Field(..., min_length=3, max_length=220)
    category: Optional[str] = None
    incident_type: Optional[str] = None
    severity: str = "medium"
    data_source: Optional[str] = None
    detection_source: Optional[str] = None
    analysis_method: str = "officer_submission"
    is_demo: bool = False
    confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    confidence_score: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    location_name: str = Field(..., min_length=2, max_length=200)
    sector_id: Optional[int] = None
    image_url: Optional[str] = None
    image_path: Optional[str] = None
    annotated_image_url: Optional[str] = None
    secondary_image_url: Optional[str] = None
    description: str = ""
    ai_summary: str = ""
    metadata_json: str = "{}"
    assigned_unit: str = ""

    @field_validator("severity")
    @classmethod
    def check_severity(cls, v: str) -> str:
        return normalize_severity(v)


class IncidentUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=3, max_length=220)
    category: Optional[str] = None
    incident_type: Optional[str] = None
    severity: Optional[str] = None
    latitude: Optional[float] = Field(default=None, ge=-90.0, le=90.0)
    longitude: Optional[float] = Field(default=None, ge=-180.0, le=180.0)
    location_name: Optional[str] = None
    description: Optional[str] = None
    assigned_unit: Optional[str] = None
    verification_notes: Optional[str] = None


class IncidentStatusUpdate(BaseModel):
    status: str
    verification_notes: str = ""
    remarks: Optional[str] = None
    assigned_unit: Optional[str] = None

    @field_validator("status")
    @classmethod
    def check_status(cls, v: str) -> str:
        return normalize_status(v)


class IncidentOut(BaseModel):
    id: int
    incident_code: str
    title: str
    category: str
    incident_type: str
    severity: str
    status: str
    data_source: str
    detection_source: str
    analysis_method: str
    is_demo: bool
    external_source_id: Optional[str] = None
    confidence: Optional[float] = None
    confidence_score: Optional[float] = None
    latitude: float
    longitude: float
    location_name: str
    sector_id: Optional[int]
    detected_at: datetime
    image_url: Optional[str]
    image_path: Optional[str]
    annotated_image_url: Optional[str]
    secondary_image_url: Optional[str]
    description: str
    ai_summary: str
    metadata_json: str
    assigned_unit: str
    verified_by_id: Optional[int]
    verified_at: Optional[datetime]
    verification_notes: str
    created_at: datetime
    updated_at: Optional[datetime]
    action_logs: List[IncidentHistoryOut] = []
    history: List[IncidentHistoryOut] = []

    model_config = {"from_attributes": True}


class AlertCreate(BaseModel):
    incident_id: int
    message: str = Field(..., min_length=3)
    priority: str = "MEDIUM"

    @field_validator("priority")
    @classmethod
    def check_priority(cls, v: str) -> str:
        return normalize_severity(v).upper()


class AlertOut(BaseModel):
    id: int
    incident_id: int
    message: str
    priority: str
    is_read: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class UploadedImageOut(BaseModel):
    id: int
    filename: str
    original_filename: str
    file_path: str
    image_type: str
    file_size_bytes: int
    mime_type: str
    width: Optional[int]
    height: Optional[int]
    processed_summary: str
    uploaded_by: int
    uploaded_at: datetime

    model_config = {"from_attributes": True}


class AnalysisResponse(BaseModel):
    module: str
    analysis_mode: str
    is_trained_dl_model: bool
    model_notice: str
    detected: bool
    suggested_category: str
    suggested_severity: str
    confidence: Optional[float] = None
    summary: str
    metrics: Dict[str, Any]
    original_image_url: str
    annotated_image_url: str
    secondary_image_url: Optional[str] = None
    incident: Optional[IncidentOut] = None


class DetectionAnalyzeResponse(BaseModel):
    status: str
    category: str
    model_name: str
    model_configured: bool
    prediction: Optional[str] = None
    confidence_score: Optional[float] = None
    message: str
    incident_created: bool = False
    incident: Optional[IncidentOut] = None
    uploaded_image: UploadedImageOut
    processing_info: Dict[str, Any]


class SyncLogOut(BaseModel):
    id: int
    job_name: str
    status: str
    records_fetched: int
    new_incidents_created: int
    duplicates_skipped: int
    message: str
    started_at: datetime
    completed_at: datetime

    model_config = {"from_attributes": True}


class SatelliteObservationOut(BaseModel):
    id: int
    sector_id: int
    scene_id: str
    acquisition_date: datetime
    source: str
    platform: str
    resolution: str
    cloud_cover_pct: Optional[float]
    mgrs_tile: Optional[str]
    preview_url: Optional[str]
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class SatelliteComparisonOut(BaseModel):
    id: int
    sector_id: int
    baseline_scene_id: str
    current_scene_id: str
    baseline_date: datetime
    current_date: datetime
    baseline_cloud_pct: Optional[float] = None
    current_cloud_pct: Optional[float] = None
    source_provider: Optional[str] = None
    bbox_json: Optional[str] = None
    baseline_image_url: Optional[str] = None
    current_image_url: Optional[str] = None
    overlay_image_url: Optional[str] = None
    heatmap_image_url: Optional[str] = None
    mean_ndvi_before: Optional[float] = None
    mean_ndvi_after: Optional[float] = None
    vegetation_loss_pct: Optional[float] = None
    loss_patches: Optional[int] = None
    analysis_task: str
    method: str
    model_configured: bool
    change_score: Optional[float]
    status: str
    review_status: Optional[str] = "pending_review"
    reviewed_by_name: Optional[str] = None
    review_notes: Optional[str] = ""
    reviewed_at: Optional[datetime] = None
    extra_metadata_json: Optional[str] = "{}"
    summary: str
    incident_id: Optional[int]
    created_at: datetime

    model_config = {"from_attributes": True}


class DeforestationCompareRequest(BaseModel):
    sector_id: int
    baseline_scene_id: Optional[str] = None
    current_scene_id: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    max_cloud_cover: float = Field(default=30.0, ge=0.0, le=100.0)
    create_incident_for_review: bool = False


class LandslideCompareRequest(BaseModel):
    sector_id: int
    baseline_scene_id: Optional[str] = None
    current_scene_id: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    max_cloud_cover: float = Field(default=35.0, ge=0.0, le=100.0)
    min_slope_deg: float = Field(default=15.0, ge=0.0, le=60.0)
    create_incident_for_review: bool = False


class ComparisonReviewRequest(BaseModel):
    review_status: str = Field(
        ...,
        pattern="^(pending_review|potential_deforestation_verified|potential_landslide_verified|responding|false_positive|escalated_field_check)$",
    )
    review_notes: str = ""


class CameraTrapSubmissionOut(BaseModel):
    id: int
    station_id: Optional[int]
    source_type: str = "camera_trap_upload"
    submission_kind: str = "wildlife_sighting"
    filename: str
    file_path: str
    annotated_file_path: Optional[str] = None
    captured_at: datetime
    yolo_configured: bool
    model_status: str = "MODEL_NOT_CONFIGURED"
    detected_species: Optional[str] = None
    species_category: Optional[str] = None
    confidence: Optional[float] = None
    detections_json: str = "[]"
    detections: List[Dict[str, Any]] = Field(default_factory=list)
    verification_status: str = "Potential AI Detection — Pending Officer Verification"
    injury_status: str
    hunting_flag: bool
    officer_notes: str = ""
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    location_name: Optional[str] = None
    processing_status: str
    review_status: str = "pending"
    reviewed_by_name: Optional[str] = None
    review_notes: str = ""
    reviewed_at: Optional[datetime] = None
    summary: str
    incident_id: Optional[int] = None
    created_at: datetime

    @model_validator(mode="after")
    def _populate_detection_metadata(self) -> "CameraTrapSubmissionOut":
        if not self.detections and self.detections_json:
            try:
                parsed = json.loads(self.detections_json)
                if isinstance(parsed, list):
                    self.detections = parsed
            except (ValueError, TypeError):
                self.detections = []
        if self.review_status and self.review_status != "pending":
            self.verification_status = f"Officer Reviewed ({self.review_status})"
        elif self.source_type == "manual_field_report" and not self.detections:
            self.verification_status = "Manual Field Report — Pending Officer Verification"
        else:
            self.verification_status = "Potential AI Detection — Pending Officer Verification"
        return self

    model_config = {"from_attributes": True}


class WildlifeReviewRequest(BaseModel):
    review_status: str = Field(..., pattern="^(pending|verified|responding|resolved|rejected)$")
    review_notes: str = ""
    assigned_unit: str = ""
    species_category: Optional[str] = None
    species_label: Optional[str] = None
    requires_immediate_attention: bool = False


class FieldReportCreate(BaseModel):
    title: str = Field(..., min_length=3, max_length=220)
    category: str = Field(..., description="ANIMAL_HUNTING, INJURED_ANIMAL, or WILDLIFE_SIGHTING")
    severity: str = "high"
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    location_name: str = Field(..., min_length=2, max_length=200)
    species: Optional[str] = None
    evidence_notes: str = Field(..., min_length=5)
    station_code: Optional[str] = None


class FireHotspotOut(BaseModel):
    id: int
    source_key: str
    sector_id: Optional[int]
    latitude: float
    longitude: float
    bright_ti4: Optional[float]
    bright_ti5: Optional[float]
    frp: Optional[float]
    scan: Optional[float]
    track: Optional[float]
    acq_date: str
    acq_time: str
    acquired_at: datetime
    satellite: Optional[str]
    instrument: Optional[str]
    confidence: Optional[str]
    daynight: Optional[str]
    version: Optional[str]
    api_source: str
    is_live_latest: bool
    incident_id: Optional[int]
    synced_at: datetime

    model_config = {"from_attributes": True}
