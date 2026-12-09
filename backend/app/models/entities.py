from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from app.database.base import Base


def utcnow():
    return datetime.now(timezone.utc)


CATEGORY_TO_ENUM = {
    "forest_fire": "FOREST_FIRE",
    "deforestation": "DEFORESTATION",
    "landslide": "LANDSLIDE",
    "poaching_alert": "ANIMAL_HUNTING",
    "injured_animal": "INJURED_ANIMAL",
    "wildlife_sighting": "WILDLIFE_SIGHTING",
}


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    full_name = Column(String(150), nullable=False)
    badge_id = Column(String(64), unique=True, nullable=False)
    role = Column(String(50), default="officer", nullable=False, index=True)
    division = Column(String(150), default="Nilambur North Forest Division")
    phone = Column(String(40), default="+91 94470 11223")
    hashed_password = Column(String(255), nullable=False)
    is_active = Column(Boolean, default=True)
    confidence_threshold = Column(Float, default=0.55)
    email_alerts_enabled = Column(Boolean, default=True)
    sms_alerts_enabled = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    verified_incidents = relationship("Incident", back_populates="verified_by")
    uploaded_images = relationship("UploadedImage", back_populates="uploader")


class RevokedToken(Base):
    __tablename__ = "revoked_tokens"

    id = Column(Integer, primary_key=True, index=True)
    jti = Column(String(64), unique=True, index=True, nullable=False)
    revoked_at = Column(DateTime(timezone=True), default=utcnow)


class ForestSector(Base):
    __tablename__ = "forest_sectors"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(32), unique=True, nullable=False)
    name = Column(String(150), nullable=False)
    division = Column(String(150), nullable=False)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    area_sq_km = Column(Float, nullable=False)
    radius_km = Column(Float, default=25.0)
    canopy_cover_pct = Column(Float, default=82.0)
    ndvi_mean = Column(Float, default=0.72)
    risk_level = Column(String(32), default="low")
    last_satellite_source = Column(String(64), default="Sentinel-2 L2A")
    last_satellite_pass = Column(DateTime(timezone=True), default=utcnow)
    next_expected_pass = Column(DateTime(timezone=True), default=utcnow)
    cloud_cover_pct = Column(Float, default=14.0)
    imagery_status = Column(String(64), default="Available")
    active_camera_traps = Column(Integer, default=6)
    active_sensors = Column(Integer, default=4)

    incidents = relationship("Incident", back_populates="sector")
    camera_traps = relationship("CameraTrapStation", back_populates="sector")
    satellite_observations = relationship("SatelliteObservation", back_populates="sector")


class CameraTrapStation(Base):
    __tablename__ = "camera_trap_stations"

    id = Column(Integer, primary_key=True, index=True)
    station_code = Column(String(40), unique=True, nullable=False)
    name = Column(String(150), nullable=False)
    sector_id = Column(Integer, ForeignKey("forest_sectors.id"), nullable=True)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    status = Column(String(32), default="online")
    battery_pct = Column(Integer, default=88)
    last_trigger_at = Column(DateTime(timezone=True), default=utcnow)
    total_captures = Column(Integer, default=0)

    sector = relationship("ForestSector", back_populates="camera_traps")
    submissions = relationship("CameraTrapSubmission", back_populates="station")


class Incident(Base):
    __tablename__ = "incidents"

    id = Column(Integer, primary_key=True, index=True)
    incident_code = Column(String(40), unique=True, index=True, nullable=False)
    external_source_id = Column(String(180), unique=True, index=True, nullable=True)
    title = Column(String(220), nullable=False)
    category = Column(String(50), index=True, nullable=False)
    severity = Column(String(32), index=True, default="medium")
    status = Column(String(32), index=True, default="pending")
    data_source = Column(String(64), default="demo_sample")
    analysis_method = Column(String(120), default="cv_baseline")
    is_demo = Column(Boolean, default=False, index=True)
    confidence = Column(Float, nullable=True, default=None)
    latitude = Column(Float, nullable=False, index=True)
    longitude = Column(Float, nullable=False, index=True)
    location_name = Column(String(200), nullable=False, index=True)
    sector_id = Column(Integer, ForeignKey("forest_sectors.id"), nullable=True)
    detected_at = Column(DateTime(timezone=True), default=utcnow, index=True)
    image_url = Column(String(500), nullable=True)
    annotated_image_url = Column(String(500), nullable=True)
    secondary_image_url = Column(String(500), nullable=True)
    description = Column(Text, default="")
    ai_summary = Column(Text, default="")
    metadata_json = Column(Text, default="{}")
    assigned_unit = Column(String(150), default="")
    verified_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    verified_at = Column(DateTime(timezone=True), nullable=True)
    verification_notes = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    sector = relationship("ForestSector", back_populates="incidents")
    verified_by = relationship("User", back_populates="verified_incidents")
    action_logs = relationship(
        "IncidentHistory",
        back_populates="incident",
        cascade="all, delete-orphan",
        order_by="IncidentHistory.updated_at.desc()",
    )
    alerts = relationship(
        "Alert",
        back_populates="incident",
        cascade="all, delete-orphan",
        order_by="Alert.created_at.desc()",
    )

    @property
    def incident_type(self) -> str:
        return CATEGORY_TO_ENUM.get(self.category, self.category.upper())

    @property
    def confidence_score(self):
        return self.confidence

    @property
    def image_path(self):
        return self.image_url

    @property
    def detection_source(self) -> str:
        return self.data_source

    @property
    def history(self):
        return self.action_logs


class Alert(Base):
    __tablename__ = "alerts"

    id = Column(Integer, primary_key=True, index=True)
    incident_id = Column(Integer, ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True)
    message = Column(Text, nullable=False)
    priority = Column(String(32), default="MEDIUM", index=True, nullable=False)
    is_read = Column(Boolean, default=False, index=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, index=True)

    incident = relationship("Incident", back_populates="alerts")


class UploadedImage(Base):
    __tablename__ = "uploaded_images"

    id = Column(Integer, primary_key=True, index=True)
    filename = Column(String(255), nullable=False)
    original_filename = Column(String(255), nullable=False)
    file_path = Column(String(500), nullable=False)
    image_type = Column(String(64), index=True, nullable=False)
    file_size_bytes = Column(Integer, nullable=False)
    mime_type = Column(String(100), nullable=False)
    width = Column(Integer, nullable=True)
    height = Column(Integer, nullable=True)
    processed_summary = Column(Text, default="")
    uploaded_by = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    uploaded_at = Column(DateTime(timezone=True), default=utcnow, index=True)

    uploader = relationship("User", back_populates="uploaded_images")


class IncidentHistory(Base):
    __tablename__ = "incident_history"

    id = Column(Integer, primary_key=True, index=True)
    incident_id = Column(Integer, ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True)
    previous_status = Column(String(32), nullable=True)
    new_status = Column(String(32), nullable=False)
    updated_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    actor_name = Column(String(150), nullable=False)
    remarks = Column(Text, default="")
    updated_at = Column(DateTime(timezone=True), default=utcnow, index=True)

    incident = relationship("Incident", back_populates="action_logs")

    @property
    def actor_id(self):
        return self.updated_by

    @property
    def note(self) -> str:
        return self.remarks

    @property
    def created_at(self):
        return self.updated_at


class SyncLog(Base):
    __tablename__ = "sync_logs"

    id = Column(Integer, primary_key=True, index=True)
    job_name = Column(String(64), index=True, nullable=False)
    status = Column(String(32), index=True, nullable=False)
    records_fetched = Column(Integer, default=0)
    new_incidents_created = Column(Integer, default=0)
    duplicates_skipped = Column(Integer, default=0)
    message = Column(Text, default="")
    started_at = Column(DateTime(timezone=True), default=utcnow, index=True)
    completed_at = Column(DateTime(timezone=True), default=utcnow)


class SatelliteObservation(Base):
    __tablename__ = "satellite_observations"

    id = Column(Integer, primary_key=True, index=True)
    sector_id = Column(Integer, ForeignKey("forest_sectors.id", ondelete="CASCADE"), nullable=False, index=True)
    scene_id = Column(String(180), unique=True, index=True, nullable=False)
    acquisition_date = Column(DateTime(timezone=True), index=True, nullable=False)
    source = Column(String(120), nullable=False)
    platform = Column(String(64), default="sentinel-2")
    resolution = Column(String(64), default="10m")
    cloud_cover_pct = Column(Float, nullable=True)
    mgrs_tile = Column(String(32), nullable=True)
    bbox_json = Column(Text, default="[]")
    preview_url = Column(String(1000), nullable=True)
    status = Column(String(40), default="indexed")
    created_at = Column(DateTime(timezone=True), default=utcnow)

    sector = relationship("ForestSector", back_populates="satellite_observations")


class SatelliteComparison(Base):
    __tablename__ = "satellite_comparisons"

    id = Column(Integer, primary_key=True, index=True)
    sector_id = Column(Integer, ForeignKey("forest_sectors.id", ondelete="CASCADE"), nullable=False, index=True)
    baseline_scene_id = Column(String(180), nullable=False)
    current_scene_id = Column(String(180), nullable=False)
    baseline_date = Column(DateTime(timezone=True), nullable=False)
    current_date = Column(DateTime(timezone=True), nullable=False)
    baseline_cloud_pct = Column(Float, nullable=True)
    current_cloud_pct = Column(Float, nullable=True)
    source_provider = Column(String(140), default="ESA Copernicus Sentinel-2 L2A (Planetary Computer)")
    bbox_json = Column(Text, default="[]")
    baseline_image_url = Column(String(500), nullable=True)
    current_image_url = Column(String(500), nullable=True)
    overlay_image_url = Column(String(500), nullable=True)
    heatmap_image_url = Column(String(500), nullable=True)
    mean_ndvi_before = Column(Float, nullable=True)
    mean_ndvi_after = Column(Float, nullable=True)
    vegetation_loss_pct = Column(Float, nullable=True)
    loss_patches = Column(Integer, nullable=True)
    analysis_task = Column(String(64), nullable=False)  # deforestation | landslide
    method = Column(String(120), nullable=False)
    model_configured = Column(Boolean, default=False)
    change_score = Column(Float, nullable=True)
    status = Column(String(64), default="awaiting_trained_model")
    review_status = Column(String(64), default="pending_review", index=True)
    reviewed_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_by_name = Column(String(150), nullable=True)
    review_notes = Column(Text, default="")
    reviewed_at = Column(DateTime(timezone=True), nullable=True)
    extra_metadata_json = Column(Text, default="{}")
    summary = Column(Text, default="")
    incident_id = Column(Integer, ForeignKey("incidents.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    sector = relationship("ForestSector")


class CameraTrapSubmission(Base):
    __tablename__ = "camera_trap_submissions"

    id = Column(Integer, primary_key=True, index=True)
    station_id = Column(Integer, ForeignKey("camera_trap_stations.id", ondelete="SET NULL"), nullable=True, index=True)
    source_type = Column(String(40), default="camera_trap_upload", index=True, nullable=False)
    submission_kind = Column(String(40), default="wildlife_sighting", index=True, nullable=False)
    filename = Column(String(255), unique=True, nullable=False)
    file_path = Column(String(500), nullable=False)
    annotated_file_path = Column(String(500), nullable=True)
    captured_at = Column(DateTime(timezone=True), default=utcnow, index=True)
    yolo_configured = Column(Boolean, default=False)
    model_status = Column(String(64), default="MODEL_NOT_CONFIGURED", nullable=False)
    detected_species = Column(String(150), nullable=True)
    species_category = Column(String(64), nullable=True)
    confidence = Column(Float, nullable=True)
    detections_json = Column(Text, default="[]")
    injury_status = Column(String(64), default="not_evaluated")
    hunting_flag = Column(Boolean, default=False)
    officer_notes = Column(Text, default="")
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    location_name = Column(String(200), nullable=True)
    processing_status = Column(String(64), default="preprocessed_awaiting_yolo")
    review_status = Column(String(40), default="pending", index=True)
    reviewed_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_by_name = Column(String(150), nullable=True)
    review_notes = Column(Text, default="")
    reviewed_at = Column(DateTime(timezone=True), nullable=True)
    uploaded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    summary = Column(Text, default="")
    incident_id = Column(Integer, ForeignKey("incidents.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    station = relationship("CameraTrapStation", back_populates="submissions")


class FireHotspot(Base):
    __tablename__ = "fire_hotspots"

    id = Column(Integer, primary_key=True, index=True)
    source_key = Column(String(180), unique=True, index=True, nullable=False)
    sector_id = Column(Integer, ForeignKey("forest_sectors.id", ondelete="SET NULL"), nullable=True, index=True)
    latitude = Column(Float, nullable=False, index=True)
    longitude = Column(Float, nullable=False, index=True)
    bright_ti4 = Column(Float, nullable=True)
    bright_ti5 = Column(Float, nullable=True)
    frp = Column(Float, nullable=True)
    scan = Column(Float, nullable=True)
    track = Column(Float, nullable=True)
    acq_date = Column(String(16), index=True, nullable=False)
    acq_time = Column(String(8), nullable=False)
    acquired_at = Column(DateTime(timezone=True), index=True, nullable=False)
    satellite = Column(String(32), nullable=True)
    instrument = Column(String(32), nullable=True)
    confidence = Column(String(32), nullable=True)
    daynight = Column(String(8), nullable=True)
    version = Column(String(32), nullable=True)
    api_source = Column(String(64), nullable=False)
    is_live_latest = Column(Boolean, default=True, index=True, nullable=False)
    incident_id = Column(Integer, ForeignKey("incidents.id", ondelete="SET NULL"), nullable=True)
    synced_at = Column(DateTime(timezone=True), default=utcnow, index=True)

    sector = relationship("ForestSector")


IncidentActionLog = IncidentHistory
