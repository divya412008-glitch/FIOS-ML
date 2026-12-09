import json
from datetime import datetime, timedelta, timezone

import cv2
import numpy as np
from sqlalchemy.orm import Session

from app.core.config import UPLOADS_DIR
from app.core.security import hash_password
from app.models.entities import (
    Alert,
    CameraTrapStation,
    ForestSector,
    Incident,
    IncidentHistory,
    User,
)


def _generate_demo_visuals() -> dict[str, str]:
    """Generate deterministic local demonstration sample images so thumbnails never break."""
    demo_dir = UPLOADS_DIR / "originals"
    demo_dir.mkdir(parents=True, exist_ok=True)

    specs = {
        "fire": ("demo_fire_sector.png", (38, 62, 42), (35, 110, 235), "DEMO SATELLITE SAMPLE - THERMAL ANOMALY"),
        "deforestation": ("demo_deforestation_sector.png", (42, 78, 45), (72, 115, 152), "DEMO SENTINEL-2 SAMPLE - CANOPY LOSS"),
        "landslide": ("demo_landslide_sector.png", (46, 74, 48), (85, 108, 138), "DEMO TERRAIN SAMPLE - SLOPE SCAR"),
        "wildlife": ("demo_wildlife_trap.png", (30, 44, 34), (175, 200, 175), "DEMO CAMERA-TRAP SAMPLE - ELEPHANT HERD"),
        "injury": ("demo_injured_wildlife.png", (35, 48, 38), (110, 170, 230), "DEMO CAMERA-TRAP SAMPLE - INJURED DEER"),
        "poaching": ("demo_poaching_alert.png", (28, 36, 30), (95, 115, 225), "DEMO SENSOR + TRAP SAMPLE - NIGHT INTRUSION"),
    }

    rng = np.random.default_rng(42)
    paths: dict[str, str] = {}

    for key, (filename, bg_bgr, accent_bgr, label) in specs.items():
        file_path = demo_dir / filename
        if not file_path.exists():
            img = np.zeros((420, 680, 3), dtype=np.uint8)
            img[:] = bg_bgr
            noise = rng.integers(-14, 15, size=(420, 680, 3), dtype=np.int16)
            img = np.clip(img.astype(np.int16) + noise, 0, 255).astype(np.uint8)

            for _ in range(36):
                cx = int(rng.integers(40, 640))
                cy = int(rng.integers(40, 360))
                r = int(rng.integers(18, 62))
                shade = tuple(int(max(0, min(255, c + rng.integers(-18, 22)))) for c in bg_bgr)
                cv2.circle(img, (cx, cy), r, shade, -1)

            cv2.ellipse(img, (350, 205), (95, 58), 18, 0, 360, accent_bgr, -1)
            cv2.ellipse(img, (350, 205), (105, 66), 18, 0, 360, (235, 245, 240), 2)

            for x in range(85, 680, 110):
                cv2.line(img, (x, 0), (x, 420), (140, 165, 145), 1)
            for y in range(70, 420, 90):
                cv2.line(img, (0, y), (680, y), (140, 165, 145), 1)

            cv2.rectangle(img, (0, 378), (680, 420), (28, 38, 30), -1)
            cv2.putText(
                img,
                label,
                (16, 404),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                (236, 242, 232),
                1,
                cv2.LINE_AA,
            )
            cv2.imwrite(str(file_path), img)
        paths[key] = f"/uploads/originals/{filename}"

    return paths


def seed_initial_data(db: Session) -> None:
    """Populate initial officer accounts, sectors, camera traps, labeled demo incidents, and alerts."""
    now = datetime.now(timezone.utc)
    demo_images = _generate_demo_visuals()

    if db.query(User).count() == 0:
        users = [
            User(
                email="officer@forestvigil.in",
                full_name="Arjun Menon",
                badge_id="KL-DFO-104",
                role="admin",
                division="Nilambur North Forest Division",
                phone="+91 94470 11223",
                hashed_password=hash_password("Forest@123"),
                confidence_threshold=0.55,
            ),
            User(
                email="ranger.ananya@forestvigil.in",
                full_name="Ananya Nair",
                badge_id="KL-RFO-218",
                role="officer",
                division="Wayanad Wildlife Sanctuary",
                phone="+91 94471 44556",
                hashed_password=hash_password("Forest@123"),
                confidence_threshold=0.60,
            ),
        ]
        db.add_all(users)
        db.commit()

    officer = db.query(User).first()

    if db.query(ForestSector).count() == 0:
        sectors = [
            ForestSector(
                code="SEC-NLB-01",
                name="Nilambur North Teak Belt",
                division="Nilambur North Forest Division",
                latitude=11.2756,
                longitude=76.2244,
                area_sq_km=148.5,
                canopy_cover_pct=84.2,
                ndvi_mean=0.74,
                risk_level="high",
                last_satellite_source="Sentinel-2 L2A",
                last_satellite_pass=now - timedelta(hours=18),
                next_expected_pass=now + timedelta(days=4, hours=6),
                cloud_cover_pct=11.4,
                imagery_status="Available",
                active_camera_traps=8,
                active_sensors=6,
            ),
            ForestSector(
                code="SEC-WYD-02",
                name="Wayanad Kurichiat Range",
                division="Wayanad Wildlife Sanctuary",
                latitude=11.6854,
                longitude=76.1320,
                area_sq_km=212.0,
                canopy_cover_pct=88.6,
                ndvi_mean=0.79,
                risk_level="medium",
                last_satellite_source="Landsat-9 OLI-2",
                last_satellite_pass=now - timedelta(days=2, hours=5),
                next_expected_pass=now + timedelta(days=13, hours=19),
                cloud_cover_pct=22.0,
                imagery_status="Available",
                active_camera_traps=12,
                active_sensors=7,
            ),
            ForestSector(
                code="SEC-SVP-03",
                name="Silent Valley Buffer Zone",
                division="Mannarkkad Forest Division",
                latitude=11.1245,
                longitude=76.4472,
                area_sq_km=165.0,
                canopy_cover_pct=93.1,
                ndvi_mean=0.83,
                risk_level="medium",
                last_satellite_source="Sentinel-2 L2A",
                last_satellite_pass=now - timedelta(days=3, hours=12),
                next_expected_pass=now + timedelta(days=1, hours=12),
                cloud_cover_pct=68.5,
                imagery_status="Cloud Obscured",
                active_camera_traps=10,
                active_sensors=5,
            ),
            ForestSector(
                code="SEC-PRB-04",
                name="Parambikulam East Corridor",
                division="Parambikulam Tiger Reserve",
                latitude=10.3928,
                longitude=76.7756,
                area_sq_km=195.4,
                canopy_cover_pct=86.8,
                ndvi_mean=0.77,
                risk_level="high",
                last_satellite_source="Sentinel-2 L2A",
                last_satellite_pass=now - timedelta(hours=9),
                next_expected_pass=now + timedelta(days=4, hours=15),
                cloud_cover_pct=8.2,
                imagery_status="Available",
                active_camera_traps=14,
                active_sensors=9,
            ),
        ]
        db.add_all(sectors)
        db.commit()

    sector_map = {s.code: s for s in db.query(ForestSector).all()}

    if db.query(CameraTrapStation).count() == 0:
        traps = [
            CameraTrapStation(
                station_code="CT-WYD-04",
                name="Kurichiat Salt-Lick Cam 04",
                sector_id=sector_map["SEC-WYD-02"].id,
                latitude=11.6921,
                longitude=76.1408,
                status="online",
                battery_pct=91,
                last_trigger_at=now - timedelta(hours=3),
                total_captures=142,
            ),
            CameraTrapStation(
                station_code="CT-PRB-11",
                name="Karimala Waterhole Cam 11",
                sector_id=sector_map["SEC-PRB-04"].id,
                latitude=10.4012,
                longitude=76.7840,
                status="online",
                battery_pct=84,
                last_trigger_at=now - timedelta(hours=6),
                total_captures=218,
            ),
            CameraTrapStation(
                station_code="CT-NLB-07",
                name="Karulai Ridge Trail Cam 07",
                sector_id=sector_map["SEC-NLB-01"].id,
                latitude=11.2810,
                longitude=76.2389,
                status="low_battery",
                battery_pct=24,
                last_trigger_at=now - timedelta(hours=11),
                total_captures=89,
            ),
            CameraTrapStation(
                station_code="CT-SVP-02",
                name="Bhavani Valley Crossing Cam 02",
                sector_id=sector_map["SEC-SVP-03"].id,
                latitude=11.1310,
                longitude=76.4531,
                status="online",
                battery_pct=96,
                last_trigger_at=now - timedelta(hours=1),
                total_captures=305,
            ),
        ]
        db.add_all(traps)
        db.commit()

    if db.query(Incident).count() == 0:
        demo_incidents = [
            Incident(
                incident_code="DEMO-INC-101",
                title="[Demo] Thermal Hotspot Cluster near Karulai Dry Scrub",
                category="forest_fire",
                severity="critical",
                status="pending",
                data_source="demo_sample",
                analysis_method="demo_nasa_firms_viirs",
                is_demo=True,
                confidence=0.89,
                latitude=11.2842,
                longitude=76.2315,
                location_name="Karulai Ridge Beat, Nilambur North",
                sector_id=sector_map["SEC-NLB-01"].id,
                detected_at=now - timedelta(hours=2, minutes=15),
                image_url=demo_images["fire"],
                annotated_image_url=demo_images["fire"],
                description="Demonstration sample representing a VIIRS satellite thermal hotspot cluster requiring ground verification.",
                ai_summary="Sample demonstration entry: 342K brightness temperature anomaly over dry deciduous patch.",
                metadata_json=json.dumps({"brightness_k": 342.4, "frp_mw": 18.7, "satellite": "NOAA-20 VIIRS", "note": "Demonstration sample data"}),
                assigned_unit="Nilambur Quick Response Unit A",
            ),
            Incident(
                incident_code="DEMO-INC-102",
                title="[Demo] Canopy Clearing Detected along East Boundary",
                category="deforestation",
                severity="high",
                status="verified",
                data_source="demo_sample",
                analysis_method="demo_bitemporal_sentinel2",
                is_demo=True,
                confidence=0.82,
                latitude=10.3985,
                longitude=76.7892,
                location_name="Parambikulam East Corridor, Beat 3",
                sector_id=sector_map["SEC-PRB-04"].id,
                detected_at=now - timedelta(hours=14),
                image_url=demo_images["deforestation"],
                annotated_image_url=demo_images["deforestation"],
                description="Demonstration sample showing bi-temporal canopy reduction between baseline and follow-up satellite pass.",
                ai_summary="Sample demonstration entry: 1.8 ha estimated vegetation loss near forest boundary road.",
                metadata_json=json.dumps({"estimated_loss_ha": 1.8, "ndvi_drop": -0.31, "note": "Demonstration sample data"}),
                assigned_unit="Parambikulam Beat Patrol 2",
                verified_by_id=officer.id if officer else None,
                verified_at=now - timedelta(hours=10),
                verification_notes="Confirmed sample verification workflow for demonstration.",
            ),
            Incident(
                incident_code="DEMO-INC-103",
                title="[Demo] Post-Monsoon Slope Scar on Steep Gradient",
                category="landslide",
                severity="high",
                status="responding",
                data_source="demo_sample",
                analysis_method="demo_terrain_scar_cv",
                is_demo=True,
                confidence=0.77,
                latitude=11.1298,
                longitude=76.4581,
                location_name="Silent Valley Buffer Slope 4",
                sector_id=sector_map["SEC-SVP-03"].id,
                detected_at=now - timedelta(days=1, hours=4),
                image_url=demo_images["landslide"],
                annotated_image_url=demo_images["landslide"],
                description="Demonstration sample representing exposed earth and debris channel near patrol track.",
                ai_summary="Sample demonstration entry: 1,450 sq.m exposed bare soil scar on 31 deg slope.",
                metadata_json=json.dumps({"scar_area_sqm": 1450, "slope_deg": 31.2, "note": "Demonstration sample data"}),
                assigned_unit="Mannarkkad Field Engineering Team",
                verified_by_id=officer.id if officer else None,
                verified_at=now - timedelta(hours=20),
                verification_notes="Patrol dispatched to inspect access trail blockage.",
            ),
            Incident(
                incident_code="DEMO-INC-104",
                title="[Demo] Asian Elephant Herd Near Buffer Boundary",
                category="wildlife_sighting",
                severity="medium",
                status="resolved",
                data_source="demo_sample",
                analysis_method="demo_camera_trap_station",
                is_demo=True,
                confidence=0.91,
                latitude=11.6921,
                longitude=76.1408,
                location_name="Kurichiat Salt-Lick Cam 04, Wayanad",
                sector_id=sector_map["SEC-WYD-02"].id,
                detected_at=now - timedelta(days=2),
                image_url=demo_images["wildlife"],
                annotated_image_url=demo_images["wildlife"],
                description="Demonstration camera-trap capture showing elephant movement near buffer village road.",
                ai_summary="Sample demonstration entry: 4 individuals logged at camera-trap station CT-WYD-04.",
                metadata_json=json.dumps({"station_code": "CT-WYD-04", "species": "Elephas maximus", "count": 4, "note": "Demonstration sample data"}),
                assigned_unit="Wayanad Rapid Wildlife Team",
                verified_by_id=officer.id if officer else None,
                verified_at=now - timedelta(days=1, hours=21),
                verification_notes="Herd guided safely back into core corridor.",
            ),
            Incident(
                incident_code="DEMO-INC-105",
                title="[Demo] Limping Sambar Deer Flagged for Vet Review",
                category="injured_animal",
                severity="high",
                status="pending",
                data_source="demo_sample",
                analysis_method="demo_camera_trap_field_report",
                is_demo=True,
                confidence=0.73,
                latitude=10.4012,
                longitude=76.7840,
                location_name="Karimala Waterhole Cam 11, Parambikulam",
                sector_id=sector_map["SEC-PRB-04"].id,
                detected_at=now - timedelta(hours=5),
                image_url=demo_images["injury"],
                annotated_image_url=demo_images["injury"],
                description="Demonstration field + camera-trap report of an injured sambar deer favoring its left forelimb.",
                ai_summary="Sample demonstration entry: Camera-trap review flagged possible forelimb injury for veterinary triage.",
                metadata_json=json.dumps({"station_code": "CT-PRB-11", "species": "Sambar Deer", "vet_status": "Pending Triage", "note": "Demonstration sample data"}),
                assigned_unit="Wildlife Veterinary Unit - Zone 2",
            ),
            Incident(
                incident_code="DEMO-INC-106",
                title="[Demo] Night Acoustic + Motion Trigger near Perimeter Trail",
                category="poaching_alert",
                severity="critical",
                status="pending",
                data_source="demo_sample",
                analysis_method="demo_sensor_fusion_trap",
                is_demo=True,
                confidence=0.84,
                latitude=11.2810,
                longitude=76.2389,
                location_name="Karulai Ridge Trail Cam 07, Nilambur",
                sector_id=sector_map["SEC-NLB-01"].id,
                detected_at=now - timedelta(hours=1, minutes=10),
                image_url=demo_images["poaching"],
                annotated_image_url=demo_images["poaching"],
                description="Demonstration alert combining acoustic sensor impulse (01:42 AM) and trail camera-trap capture.",
                ai_summary="Sample demonstration entry: Unscheduled human torchlight + acoustic impulse detected on restricted trail.",
                metadata_json=json.dumps({"station_code": "CT-NLB-07", "sensor_type": "Acoustic + PIR", "time_window": "01:42 IST", "note": "Demonstration sample data"}),
                assigned_unit="Anti-Poaching Strike Squad 1",
            ),
        ]
        db.add_all(demo_incidents)
        db.commit()

        for inc in db.query(Incident).all():
            db.add(
                IncidentHistory(
                    incident_id=inc.id,
                    updated_by=officer.id if officer else None,
                    actor_name="System Seeder (Demo Dataset)",
                    previous_status=None,
                    new_status=inc.status,
                    remarks="Initial demonstration record loaded for NIELIT internship walkthrough.",
                )
            )
            db.add(
                Alert(
                    incident_id=inc.id,
                    message=f"{inc.title} ({inc.location_name})",
                    priority=inc.severity.upper(),
                    is_read=(inc.status != "pending"),
                )
            )
        db.commit()
