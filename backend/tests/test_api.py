import asyncio
import io
import os
import sys
from pathlib import Path

import cv2
import httpx
import numpy as np

TEST_DB_PATH = Path(__file__).resolve().parent / "test_forestvigil.db"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH.as_posix()}"

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.seed import seed_initial_data
from app.database.session import Base, SessionLocal, engine
from app.main import app


def _make_png_bytes(bgr_color=(40, 120, 40), hot_spot=False) -> bytes:
    img = np.zeros((160, 200, 3), dtype=np.uint8)
    img[:] = bgr_color
    if hot_spot:
        cv2.circle(img, (100, 80), 30, (20, 90, 250), -1)
    ok, buf = cv2.imencode(".png", img)
    assert ok
    return buf.tobytes()


async def _run_full_suite():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_initial_data(db)
    finally:
        db.close()

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        # 1. Health & Swagger docs
        health = await client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"
        assert "database_status" in health.json()

        docs_res = await client.get("/docs")
        assert docs_res.status_code == 200
        redoc_res = await client.get("/redoc")
        assert redoc_res.status_code == 200

        # 2. Officer Registration + Login + Logout + Role checks
        reg_res = await client.post(
            "/api/auth/register",
            json={
                "full_name": "Test Field Officer",
                "email": "field.tester@forestvigil.in",
                "password": "Password123!",
            },
        )
        assert reg_res.status_code == 201
        officer_token = reg_res.json()["access_token"]
        officer_headers = {"Authorization": f"Bearer {officer_token}"}

        # Invalid login returns 401
        bad_login = await client.post(
            "/api/auth/login",
            json={"email": "officer@forestvigil.in", "password": "wrong-password"},
        )
        assert bad_login.status_code == 401

        # Seeded admin login
        admin_login = await client.post(
            "/api/auth/login",
            json={"email": "officer@forestvigil.in", "password": "Forest@123"},
        )
        assert admin_login.status_code == 200
        admin_token = admin_login.json()["access_token"]
        admin_headers = {"Authorization": f"Bearer {admin_token}"}

        # 3. Dashboard Stats & Reports Summary
        dash = await client.get("/api/dashboard/stats", headers=admin_headers)
        assert dash.status_code == 200
        assert dash.json()["total_incidents"] >= 6

        summary = await client.get("/api/reports/summary", headers=admin_headers)
        assert summary.status_code == 200

        analytics = await client.get("/api/reports/analytics", headers=admin_headers)
        assert analytics.status_code == 200
        assert "resolution_statistics" in analytics.json()

        csv_res = await client.get("/api/reports/export/csv", headers=admin_headers)
        assert csv_res.status_code == 200
        assert "text/csv" in csv_res.headers["content-type"]

        # 4. Incident CRUD + Filtering + History + Role Authorization
        create_inc = await client.post(
            "/api/incidents",
            headers=officer_headers,
            json={
                "title": "Pytest Smoke Plume Report",
                "incident_type": "FOREST_FIRE",
                "severity": "HIGH",
                "latitude": 11.31,
                "longitude": 76.25,
                "location_name": "Nilambur Valley Ridge",
                "description": "Tower lookout sighting",
            },
        )
        assert create_inc.status_code == 201
        inc_id = create_inc.json()["id"]
        assert create_inc.json()["incident_type"] == "FOREST_FIRE"

        # Invalid coordinates rejected
        bad_coords = await client.post(
            "/api/incidents",
            headers=officer_headers,
            json={
                "title": "Bad Coords",
                "incident_type": "FOREST_FIRE",
                "severity": "HIGH",
                "latitude": 120.0,
                "longitude": 76.25,
                "location_name": "Invalid",
            },
        )
        assert bad_coords.status_code == 422

        # Filter by category + location
        filtered = await client.get(
            "/api/incidents?category=FOREST_FIRE&location=Nilambur",
            headers=officer_headers,
        )
        assert filtered.status_code == 200
        assert any(i["id"] == inc_id for i in filtered.json())

        # Update incident info (PUT)
        put_res = await client.put(
            f"/api/incidents/{inc_id}",
            headers=officer_headers,
            json={"title": "Updated Smoke Plume Report"},
        )
        assert put_res.status_code == 200
        assert put_res.json()["title"] == "Updated Smoke Plume Report"

        # Update status (PATCH) + History tracking
        patch_res = await client.patch(
            f"/api/incidents/{inc_id}/status",
            headers=officer_headers,
            json={"status": "VERIFIED", "remarks": "Confirmed by beat patrol"},
        )
        assert patch_res.status_code == 200
        assert patch_res.json()["status"] == "verified"
        assert len(patch_res.json()["history"]) >= 2

        # Regular officer cannot delete incident (403), admin can (204)
        forbid_del = await client.delete(f"/api/incidents/{inc_id}", headers=officer_headers)
        assert forbid_del.status_code == 403

        ok_del = await client.delete(f"/api/incidents/{inc_id}", headers=admin_headers)
        assert ok_del.status_code == 204

        # 5. Image Uploads & Validation
        img_bytes = _make_png_bytes(bgr_color=(30, 85, 35), hot_spot=True)
        upload_res = await client.post(
            "/api/uploads/satellite",
            headers=officer_headers,
            files={"file": ("sentinel_patch.png", io.BytesIO(img_bytes), "image/png")},
        )
        assert upload_res.status_code == 201
        img_id = upload_res.json()["id"]
        assert upload_res.json()["width"] == 200

        file_dl = await client.get(f"/api/uploads/file/{img_id}", headers=officer_headers)
        assert file_dl.status_code == 200

        bad_ext = await client.post(
            "/api/uploads/satellite",
            headers=officer_headers,
            files={"file": ("malware.exe", io.BytesIO(b"notanimage"), "application/octet-stream")},
        )
        assert bad_ext.status_code == 400

        # 6. Modular ML Common Prediction Endpoint (honest configured vs unconfigured status)
        detect_res = await client.post(
            "/api/detection/analyze",
            headers=officer_headers,
            files={"file": ("check.png", io.BytesIO(img_bytes), "image/png")},
            data={"category": "FOREST_FIRE"},
        )
        assert detect_res.status_code == 200
        detect_json = detect_res.json()
        assert detect_json["model_configured"] is True
        assert detect_json["status"] == "INFERENCE_COMPLETED"
        assert detect_json["prediction"] is None
        assert detect_json["confidence_score"] is None
        assert detect_json["incident_created"] is False

        injury_detect_res = await client.post(
            "/api/detection/analyze",
            headers=officer_headers,
            files={"file": ("injury_check.png", io.BytesIO(img_bytes), "image/png")},
            data={"category": "INJURED_ANIMAL"},
        )
        assert injury_detect_res.status_code == 200
        assert injury_detect_res.json()["model_configured"] is False
        assert injury_detect_res.json()["status"] == "model_not_configured"
        assert injury_detect_res.json()["prediction"] is None
        assert injury_detect_res.json()["confidence_score"] is None

        # 7. Alerts Management
        alerts_res = await client.get("/api/alerts", headers=officer_headers)
        assert alerts_res.status_code == 200
        assert len(alerts_res.json()) >= 1
        first_alert_id = alerts_res.json()[0]["id"]

        unread_res = await client.get("/api/alerts/unread-count", headers=officer_headers)
        assert unread_res.status_code == 200

        mark_read = await client.patch(f"/api/alerts/{first_alert_id}/read", headers=officer_headers)
        assert mark_read.status_code == 200
        assert mark_read.json()["is_read"] is True

        # 8. Map & Satellite Endpoints
        map_res = await client.get(
            "/api/map/incidents?min_lat=10.0&max_lat=12.0&min_lng=75.0&max_lng=77.5",
            headers=officer_headers,
        )
        assert map_res.status_code == 200
        assert map_res.json()["count"] >= 1
        assert map_res.json()["geojson"]["type"] == "FeatureCollection"

        bad_bbox = await client.get(
            "/api/map/incidents?min_lat=15.0&max_lat=10.0&min_lng=75.0&max_lng=77.5",
            headers=officer_headers,
        )
        assert bad_bbox.status_code == 422

        sat_s2 = await client.get("/api/satellite/sentinel2", headers=officer_headers)
        assert sat_s2.status_code == 200
        assert sat_s2.json()["is_continuous_video"] is False

        sat_gee = await client.get("/api/satellite/earth-engine", headers=officer_headers)
        assert sat_gee.status_code == 200

        sat_firms = await client.get("/api/satellite/firms", headers=officer_headers)
        assert sat_firms.status_code == 200

        # Invalid date range rejected cleanly
        bad_dates = await client.post(
            "/api/satellite/sentinel2/search",
            headers=officer_headers,
            json={"start_date": "2026-12-04", "end_date": "2026-11-01"},
        )
        assert bad_dates.status_code == 422

        # Disallowed preview proxy origin rejected cleanly
        bad_preview = await client.get(
            "/api/satellite/sentinel2/preview?url=https://example.com/fake.png"
        )
        assert bad_preview.status_code == 400

        # 8b. Automated Background Sync & Wildlife Ingestion & Sector Management
        auto_status = await client.get("/api/automation/status", headers=admin_headers)
        assert auto_status.status_code == 200
        assert "jobs" in auto_status.json()

        sync_trap = await client.post("/api/automation/sync-now/camera_trap", headers=admin_headers)
        assert sync_trap.status_code == 200
        assert sync_trap.json()["status"] == "success"

        trap_ingest = await client.post(
            "/api/wildlife/ingest",
            headers=officer_headers,
            files={"file": ("cam_01.png", io.BytesIO(img_bytes), "image/png")},
            data={"station_code": "CT-WYD-04"},
        )
        from app.ml.registry import MODEL_REGISTRY as _TEST_REG
        assert trap_ingest.status_code == 201
        assert trap_ingest.json()["yolo_configured"] is _TEST_REG["WILDLIFE_SIGHTING"].is_configured()
        assert trap_ingest.json()["detected_species"] is None

        fld_rep = await client.post(
            "/api/wildlife/field-report",
            headers=officer_headers,
            json={
                "title": "Field Snare Evidence",
                "category": "ANIMAL_HUNTING",
                "severity": "HIGH",
                "latitude": 11.69,
                "longitude": 76.14,
                "location_name": "Kurichiat Trail",
                "evidence_notes": "Metallic wire snare recovered by beat patrol.",
            },
        )
        assert fld_rep.status_code == 201
        assert fld_rep.json()["incident_type"] == "ANIMAL_HUNTING"

        # Sector creation requires admin/senior_ranger
        forbid_sec = await client.post(
            "/api/monitoring/sectors",
            headers=officer_headers,
            json={
                "code": "SEC-TST-99",
                "name": "Test Sector",
                "division": "Test Div",
                "latitude": 11.5,
                "longitude": 76.5,
                "area_sq_km": 50.0,
            },
        )
        assert forbid_sec.status_code == 403

        ok_sec = await client.post(
            "/api/monitoring/sectors",
            headers=admin_headers,
            json={
                "code": "SEC-TST-99",
                "name": "Test Sector",
                "division": "Test Div",
                "latitude": 11.5,
                "longitude": 76.5,
                "area_sq_km": 50.0,
            },
        )
        assert ok_sec.status_code == 201

        obs_res = await client.get("/api/satellite/observations", headers=admin_headers)
        assert obs_res.status_code == 200
        comp_res = await client.get("/api/satellite/comparisons", headers=admin_headers)
        assert comp_res.status_code == 200

        # 9. Logout revokes JWT token
        logout_res = await client.post("/api/auth/logout", headers=officer_headers)
        assert logout_res.status_code == 200

        after_logout = await client.get("/api/auth/me", headers=officer_headers)
        assert after_logout.status_code == 401


def test_full_backend_workflow():
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()
    try:
        asyncio.run(_run_full_suite())
    finally:
        engine.dispose()
        if TEST_DB_PATH.exists():
            TEST_DB_PATH.unlink()
def test_phase5_wildlife_pipeline_and_protection(monkeypatch):
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()
    try:
        Base.metadata.create_all(bind=engine)
        db = SessionLocal()
        try:
            seed_initial_data(db)
        finally:
            db.close()

        from app.core.config import settings as _app_settings
        monkeypatch.setattr(_app_settings, "WILDLIFE_YOLO_WEIGHTS_PATH", "")

        async def _run():
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                login_res = await client.post(
                    "/api/auth/login",
                    json={"email": "officer@forestvigil.in", "password": "Forest@123"},
                )
                assert login_res.status_code == 200
                headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

                # 1. Pipeline status when no YOLO weights exist
                st = await client.get("/api/wildlife/status", headers=headers)
                assert st.status_code == 200
                st_json = st.json()
                assert st_json["model_status"] == "MODEL_NOT_CONFIGURED"
                assert st_json["yolo_configured"] is False
                for sp in ("elephant", "deer", "leopard", "tiger", "other_animal"):
                    assert sp in st_json["supported_categories"]

                # 2. Camera-trap upload WITHOUT trained YOLO weights -> no fake detections/confidence
                img_bytes = _make_png_bytes(bgr_color=(32, 68, 36), hot_spot=False)
                up1 = await client.post(
                    "/api/wildlife/camera-trap/upload",
                    headers=headers,
                    files={"file": ("cam_unconfigured.png", io.BytesIO(img_bytes), "image/png")},
                    data={
                        "station_code": "CT-WYD-04",
                        "submission_kind": "wildlife_sighting",
                        "officer_notes": "Night motion trigger",
                    },
                )
                assert up1.status_code == 201
                sub1 = up1.json()
                assert sub1["yolo_configured"] is False
                assert sub1["model_status"] == "MODEL_NOT_CONFIGURED"
                assert sub1["detected_species"] is None
                assert sub1["confidence"] is None
                assert sub1["injury_status"] == "not_evaluated"
                assert sub1["source_type"] == "camera_trap_upload"
                assert sub1["file_path"].startswith("/api/wildlife/media/")

                # 3. Protected media access requires authentication (401 unauthenticated, 200 authenticated)
                unauth_media = await client.get(sub1["file_path"])
                assert unauth_media.status_code == 401
                auth_media = await client.get(sub1["file_path"], headers=headers)
                assert auth_media.status_code == 200
                assert len(auth_media.content) == len(img_bytes)

                # Cannot reach protected file via static /uploads mount
                static_attempt = await client.get(f"/uploads/wildlife/{sub1['filename']}")
                assert static_attempt.status_code == 404

                # 4. Configured YOLO pipeline test (mocked trained weights + Ultralytics detection output)
                from app.ml.registry import MODEL_REGISTRY
                from app.ml.wildlife import detector as w_det

                wildlife_model = MODEL_REGISTRY["WILDLIFE_SIGHTING"]
                monkeypatch.setattr(wildlife_model, "is_configured", lambda: True)
                monkeypatch.setattr(w_det, "_ultralytics_available", lambda: True)

                class _FakeBox:
                    def __init__(self, cls_id, conf_val, xyxy):
                        self.cls = [cls_id]
                        self.conf = [conf_val]
                        self.xyxy = [xyxy]

                class _FakeRes:
                    names = {0: "Asian Elephant", 1: "person"}
                    boxes = [
                        _FakeBox(0, 0.91, [20.0, 25.0, 140.0, 130.0]),
                        _FakeBox(1, 0.84, [150.0, 30.0, 190.0, 145.0]),
                    ]

                class _FakeYolo:
                    def predict(self, source, conf=0.3, verbose=False):
                        return [_FakeRes()]

                monkeypatch.setattr(w_det, "_load_yolo_model", lambda path: _FakeYolo())

                up2 = await client.post(
                    "/api/wildlife/camera-trap/upload",
                    headers=headers,
                    files={"file": ("cam_elephant_person.png", io.BytesIO(img_bytes), "image/png")},
                    data={"station_code": "CT-WYD-04", "submission_kind": "wildlife_sighting"},
                )
                assert up2.status_code == 201
                sub2 = up2.json()
                assert sub2["yolo_configured"] is True
                assert sub2["model_status"] == "INFERENCE_COMPLETED"
                assert sub2["detected_species"] == "elephant"
                assert sub2["confidence"] == 0.91
                # Never claims injured or labels person as poacher from object detection alone
                assert sub2["injury_status"] == "not_evaluated"
                assert sub2["hunting_flag"] is False
                assert sub2["annotated_file_path"] and sub2["annotated_file_path"].startswith("/api/wildlife/media/")

                # Annotated output is also protected behind authentication
                assert (await client.get(sub2["annotated_file_path"])).status_code == 401
                assert (await client.get(sub2["annotated_file_path"], headers=headers)).status_code == 200

                # Restore unconfigured status for subsequent manual checks
                monkeypatch.setattr(wildlife_model, "is_configured", lambda: False)

                # 5. Manual injured animal report + emergency alert on officer verification
                inj_res = await client.post(
                    "/api/wildlife/reports/manual",
                    headers=headers,
                    files={"file": ("injured_elephant.png", io.BytesIO(img_bytes), "image/png")},
                    data={
                        "report_type": "injured_animal",
                        "title": "Injured elephant near stream",
                        "species_category": "elephant",
                        "species_detail": "Juvenile bull",
                        "severity": "critical",
                        "latitude": "10.4012",
                        "longitude": "76.7840",
                        "location_name": "Karimala Waterhole",
                        "evidence_notes": "Visible limp on left hind leg reported by beat guard.",
                        "requires_immediate_attention": "true",
                    },
                )
                assert inj_res.status_code == 201
                inj_sub = inj_res.json()
                assert inj_sub["source_type"] == "manual_field_report"
                assert inj_sub["confidence"] is None
                assert inj_sub["incident_id"] is not None

                # Verify separation between camera-trap and manual reports
                cam_only = await client.get("/api/wildlife/submissions?source_type=camera_trap_upload", headers=headers)
                man_only = await client.get("/api/wildlife/submissions?source_type=manual_field_report", headers=headers)
                assert all(x["source_type"] == "camera_trap_upload" for x in cam_only.json())
                assert all(x["source_type"] == "manual_field_report" for x in man_only.json())
                assert any(x["id"] == inj_sub["id"] for x in man_only.json())

                # Officer verifies injured animal -> generates CRITICAL EMERGENCY VETERINARY ALERT
                rev_inj = await client.patch(
                    f"/api/wildlife/submissions/{inj_sub['id']}/review",
                    headers=headers,
                    json={
                        "review_status": "verified",
                        "review_notes": "Veterinary team alerted.",
                        "assigned_unit": "Rapid Vet Squad 1",
                        "requires_immediate_attention": True,
                    },
                )
                assert rev_inj.status_code == 200
                assert rev_inj.json()["review_status"] == "verified"

                alerts_res = await client.get("/api/alerts", headers=headers)
                assert any(
                    a["incident_id"] == inj_sub["incident_id"]
                    and a["priority"] == "CRITICAL"
                    and "EMERGENCY VETERINARY ALERT" in a["message"]
                    for a in alerts_res.json()
                )

                # 6. Manual suspicious hunting report + responding/resolved workflow + map/dashboard presence
                hunt_res = await client.post(
                    "/api/wildlife/reports/manual",
                    headers=headers,
                    data={
                        "report_type": "suspicious_hunting",
                        "title": "Wire snares found on ridge trail",
                        "severity": "high",
                        "latitude": "11.2810",
                        "longitude": "76.2389",
                        "location_name": "Karulai Ridge Beat",
                        "evidence_notes": "Two metal wire snares recovered along stream crossing.",
                    },
                )
                assert hunt_res.status_code == 201
                hunt_sub = hunt_res.json()
                assert hunt_sub["source_type"] == "manual_field_report"

                rev_resp = await client.patch(
                    f"/api/wildlife/submissions/{hunt_sub['id']}/review",
                    headers=headers,
                    json={"review_status": "responding", "review_notes": "Patrol team en route."},
                )
                assert rev_resp.status_code == 200 and rev_resp.json()["review_status"] == "responding"

                rev_done = await client.patch(
                    f"/api/wildlife/submissions/{hunt_sub['id']}/review",
                    headers=headers,
                    json={"review_status": "resolved", "review_notes": "Snares removed and area secured."},
                )
                assert rev_done.status_code == 200 and rev_done.json()["review_status"] == "resolved"

                # Verify map & dashboard reflect wildlife incidents
                map_res = await client.get(
                    "/api/map/incidents?min_lat=10.0&max_lat=12.0&min_lng=75.5&max_lng=77.5",
                    headers=headers,
                )
                assert map_res.status_code == 200
                map_ids = [f["properties"]["id"] for f in map_res.json()["geojson"]["features"]]
                assert inj_sub["incident_id"] in map_ids

                dash = await client.get("/api/dashboard/stats", headers=headers)
                assert dash.status_code == 200
                assert dash.json()["total_wildlife_alerts"] >= 3

        asyncio.run(_run())
    finally:
        engine.dispose()
        if TEST_DB_PATH.exists():
            TEST_DB_PATH.unlink()


def test_firms_deduplication_and_no_fake_hotspots(monkeypatch):
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()
    try:
        Base.metadata.create_all(bind=engine)
        db = SessionLocal()
        try:
            seed_initial_data(db)
            from app.core.config import settings
            from app.models.entities import FireHotspot
            from app.services import firms_service

            # 1. Missing MAP_KEY returns api_key_missing with zero fabricated data
            monkeypatch.setattr(settings, "NASA_FIRMS_MAP_KEY", "")
            missing_res = firms_service.sync_firms_hotspots(db)
            assert missing_res["status"] == "api_key_missing"
            assert missing_res["map_key_configured"] is False
            assert missing_res["live_count"] == 0
            assert db.query(FireHotspot).count() == 0

            # 2. Configured MAP_KEY stores genuine API fields & deduplicates repeats
            monkeypatch.setattr(settings, "NASA_FIRMS_MAP_KEY", "test-secret-firms-key-xyz")
            sample_rows = [
                {
                    "latitude": "11.2760",
                    "longitude": "76.2250",
                    "bright_ti4": "345.2",
                    "bright_ti5": "294.1",
                    "frp": "19.4",
                    "scan": "0.4",
                    "track": "0.37",
                    "confidence": "high",
                    "acq_date": "2026-12-04",
                    "acq_time": "0515",
                    "satellite": "N20",
                    "instrument": "VIIRS",
                    "daynight": "D",
                    "version": "2.0NRT",
                }
            ]
            monkeypatch.setattr(
                firms_service,
                "_fetch_firms_dataset_csv",
                lambda map_key, dataset, bbox, days=2: sample_rows if dataset == "VIIRS_NOAA20_NRT" else [],
            )
            first_run = firms_service.sync_firms_hotspots(db)
            assert first_run["status"] == "ok"
            assert first_run["new_observations_saved"] == 1
            assert first_run["new_incidents_created"] == 1
            assert first_run["duplicates_skipped"] == 0
            assert db.query(FireHotspot).count() == 1
            stored = db.query(FireHotspot).first()
            assert stored.confidence == "high"
            assert stored.instrument == "VIIRS"

            second_run = firms_service.sync_firms_hotspots(db)
            assert second_run["new_observations_saved"] == 0
            assert second_run["new_incidents_created"] == 0
            assert second_run["duplicates_skipped"] == 1
            assert db.query(FireHotspot).count() == 1

            # 3. Secret key redaction on HTTP error
            def _raise_with_key(map_key, dataset, bbox, days=2):
                raise RuntimeError(f"Connection error for https://firms.modaps.eosdis.nasa.gov/api/area/csv/{map_key}/...")

            monkeypatch.setattr(firms_service, "_fetch_firms_dataset_csv", _raise_with_key)
            err_res = firms_service.sync_firms_hotspots(db)
            assert err_res["status"] == "api_error"
            assert "test-secret-firms-key-xyz" not in err_res["notice"]
        finally:
            db.close()
    finally:
        engine.dispose()
        if TEST_DB_PATH.exists():
            TEST_DB_PATH.unlink()
def test_sentinel2_deforestation_ndvi_and_review(monkeypatch):
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()
    try:
        Base.metadata.create_all(bind=engine)
        db = SessionLocal()
        try:
            seed_initial_data(db)
            from app.models.entities import Incident, SatelliteComparison, User
            from app.services import deforestation_service

            officer = db.query(User).first()

            fake_scenes = {
                "S2A_BEFORE": {
                    "id": "S2A_BEFORE",
                    "properties": {"datetime": "2026-10-29T05:22:31Z", "eo:cloud_cover": 8.2, "platform": "sentinel-2a", "s2:mgrs_tile": "43PFN"},
                },
                "S2B_AFTER": {
                    "id": "S2B_AFTER",
                    "properties": {"datetime": "2026-12-01T05:21:59Z", "eo:cloud_cover": 0.25, "platform": "sentinel-2b", "s2:mgrs_tile": "43PFN"},
                },
            }

            monkeypatch.setattr(
                deforestation_service,
                "_fetch_scenes_by_ids",
                lambda ids: {i: fake_scenes[i] for i in ids if i in fake_scenes},
            )

            def _mock_tci_ndvi(client, scene_id, bbox_str, size=512):
                tci = np.full((512, 512, 3), (40, 110, 45), dtype=np.uint8)
                ndvi = np.full((512, 512), 0.72, dtype=np.float32)
                if scene_id == "S2B_AFTER":
                    # Simulate localized vegetation loss patch
                    ndvi[100:200, 100:200] = 0.22
                    tci[100:200, 100:200] = (70, 95, 130)
                mask = np.ones((512, 512), dtype=bool)
                return tci, ndvi, mask

            monkeypatch.setattr(deforestation_service, "_download_aoi_tci_and_ndvi", _mock_tci_ndvi)

            res = deforestation_service.run_sentinel2_deforestation_comparison(
                db=db,
                current_user=officer,
                sector_id=1,
                baseline_scene_id="S2A_BEFORE",
                current_scene_id="S2B_AFTER",
                create_incident_for_review=False,
            )
            comp = res["comparison"]
            assert res["is_trained_dl_model"] is False
            assert comp.vegetation_loss_pct > 2.5
            assert comp.loss_patches >= 1
            assert comp.review_status == "pending_review"
            assert db.query(SatelliteComparison).count() == 1

            reviewed = deforestation_service.review_deforestation_comparison(
                db=db,
                current_user=officer,
                comparison_id=comp.id,
                review_status="potential_deforestation_verified",
                review_notes="Officer verified NDVI drop patch.",
            )
            assert reviewed.review_status == "potential_deforestation_verified"
            assert reviewed.incident_id is not None
            linked = db.query(Incident).filter(Incident.id == reviewed.incident_id).first()
            assert linked.category == "deforestation"
            assert linked.status == "verified"
        finally:
            db.close()
    finally:
        engine.dispose()
        if TEST_DB_PATH.exists():
            TEST_DB_PATH.unlink()
def test_sentinel2_landslide_dem_rainfall_and_review(monkeypatch):
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()
    try:
        Base.metadata.create_all(bind=engine)
        db = SessionLocal()
        try:
            seed_initial_data(db)
            from app.models.entities import Alert, Incident, SatelliteComparison, User
            from app.services import landslide_service

            officer = db.query(User).first()

            fake_scenes = {
                "S2A_LS_BEFORE": {
                    "id": "S2A_LS_BEFORE",
                    "properties": {"datetime": "2026-10-15T05:22:31Z", "eo:cloud_cover": 4.5, "platform": "sentinel-2a", "s2:mgrs_tile": "43PFN"},
                },
                "S2B_LS_AFTER": {
                    "id": "S2B_LS_AFTER",
                    "properties": {"datetime": "2026-11-28T05:21:59Z", "eo:cloud_cover": 1.2, "platform": "sentinel-2b", "s2:mgrs_tile": "43PFN"},
                },
            }

            monkeypatch.setattr(
                landslide_service,
                "_fetch_scenes_by_ids",
                lambda ids: {i: fake_scenes[i] for i in ids if i in fake_scenes},
            )

            def _mock_tci_ndvi(client, scene_id, bbox_str, size=512):
                tci = np.full((512, 512, 3), (45, 112, 48), dtype=np.uint8)
                ndvi = np.full((512, 512), 0.74, dtype=np.float32)
                if scene_id == "S2B_LS_AFTER":
                    ndvi[120:220, 120:220] = 0.20
                    tci[120:220, 120:220] = (90, 110, 145)
                mask = np.ones((512, 512), dtype=bool)
                return tci, ndvi, mask

            def _mock_swir_bsi(client, scene_id, bbox_str, size=512):
                bsi = np.full((512, 512), -0.35, dtype=np.float32)
                if scene_id == "S2B_LS_AFTER":
                    bsi[120:220, 120:220] = 0.12
                mask = np.ones((512, 512), dtype=bool)
                return bsi, mask

            monkeypatch.setattr(landslide_service, "_download_aoi_tci_and_ndvi", _mock_tci_ndvi)
            monkeypatch.setattr(landslide_service, "_fetch_swir_bsi", _mock_swir_bsi)
            monkeypatch.setattr(
                landslide_service,
                "_fetch_dem_and_slope",
                lambda bbox, size=512: {
                    "available": True,
                    "source": "ESA Copernicus GLO-30 DEM (30m, Planetary Computer)",
                    "dem_tile_id": "Copernicus_DSM_COG_10_N11_00_E076_00_DEM",
                    "elev_min_m": 420.0,
                    "elev_max_m": 1850.0,
                    "mean_slope_deg": 24.5,
                    "max_slope_deg": 41.2,
                    "slope_grid": np.full((512, 512), 25.0, dtype=np.float32),
                },
            )
            monkeypatch.setattr(
                landslide_service,
                "_fetch_genuine_rainfall",
                lambda lat, lon, start_d, end_d: {
                    "available": True,
                    "source": "Open-Meteo ERA5 Historical Weather Archive",
                    "period": f"{start_d.isoformat()} to {end_d.isoformat()}",
                    "total_rainfall_mm": 184.6,
                    "max_daily_rainfall_mm": 62.4,
                    "peak_rain_date": "2026-11-12",
                    "rainy_days": 8,
                    "days_observed": 44,
                },
            )

            res = landslide_service.run_sentinel2_landslide_screening(
                db=db,
                current_user=officer,
                sector_id=3,
                baseline_scene_id="S2A_LS_BEFORE",
                current_scene_id="S2B_LS_AFTER",
                min_slope_deg=15.0,
                create_incident_for_review=False,
            )
            comp = res["comparison"]
            assert comp.analysis_task == "landslide"
            assert res["is_trained_dl_model"] is False
            assert comp.vegetation_loss_pct > 2.5
            assert comp.loss_patches >= 1
            assert comp.review_status == "pending_review"
            assert res["dem"]["available"] is True
            assert res["rainfall"]["available"] is True
            assert db.query(SatelliteComparison).count() == 1

            reviewed = landslide_service.review_landslide_comparison(
                db=db,
                current_user=officer,
                comparison_id=comp.id,
                review_status="responding",
                review_notes="Field landslide response crew dispatched.",
            )
            assert reviewed.review_status == "responding"
            assert reviewed.incident_id is not None
            linked = db.query(Incident).filter(Incident.id == reviewed.incident_id).first()
            assert linked.category == "landslide"
            assert linked.status == "responding"
            alert = db.query(Alert).filter(Alert.incident_id == linked.id).first()
            assert alert is not None
        finally:
            db.close()
    finally:
        engine.dispose()
        if TEST_DB_PATH.exists():
            TEST_DB_PATH.unlink()


def test_incident_status_syncs_linked_wildlife_submission_and_preserves_notes():
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()
    try:
        Base.metadata.create_all(bind=engine)
        db = SessionLocal()
        try:
            seed_initial_data(db)
        finally:
            db.close()

        async def _run():
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                login_res = await client.post(
                    "/api/auth/login",
                    json={"email": "officer@forestvigil.in", "password": "Forest@123"},
                )
                assert login_res.status_code == 200
                headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

                # Create two wildlife incidents so switching/persisting can be verified
                man1 = await client.post(
                    "/api/wildlife/reports/manual",
                    headers=headers,
                    data={
                        "report_type": "injured_animal",
                        "title": "Injured Sambar Stag near Karimala",
                        "species_category": "deer",
                        "species_detail": "Adult stag",
                        "severity": "critical",
                        "latitude": "10.4012",
                        "longitude": "76.7840",
                        "location_name": "Karimala Waterhole",
                        "evidence_notes": "Limping reported on beat patrol.",
                        "requires_immediate_attention": "true",
                    },
                )
                assert man1.status_code == 201
                sub1 = man1.json()
                inc1_id = sub1["incident_id"]

                man2 = await client.post(
                    "/api/wildlife/reports/manual",
                    headers=headers,
                    data={
                        "report_type": "wildlife_sighting",
                        "title": "Elephant herd crossing road",
                        "species_category": "elephant",
                        "severity": "medium",
                        "latitude": "11.6921",
                        "longitude": "76.1408",
                        "location_name": "Kurichiat Trail",
                        "evidence_notes": "Herd of 6 crossing east.",
                    },
                )
                assert man2.status_code == 201
                inc2_id = man2.json()["incident_id"]

                # Step 1: Verify incident 1 via wildlife review -> creates 1 emergency alert
                rev = await client.patch(
                    f"/api/wildlife/submissions/{sub1['id']}/review",
                    headers=headers,
                    json={
                        "review_status": "verified",
                        "review_notes": "Vet unit notified",
                        "requires_immediate_attention": True,
                    },
                )
                assert rev.status_code == 200

                # Step 2: Dispatch via incident detail PATCH endpoint -> must persist unit, verification_notes,
                # sync linked CameraTrapSubmission, keep history consistent, and NOT duplicate emergency alerts
                dispatch_note = "verified injured sambar deer limping observed during field inspection. veterinary assistance required"
                patch = await client.patch(
                    f"/api/incidents/{inc1_id}/status",
                    headers=headers,
                    json={
                        "status": "responding",
                        "assigned_unit": "Nilambur Rapid squad B",
                        "verification_notes": dispatch_note,
                    },
                )
                assert patch.status_code == 200
                p_json = patch.json()
                assert p_json["status"] == "responding"
                assert p_json["assigned_unit"] == "Nilambur Rapid squad B"
                assert p_json["verification_notes"] == dispatch_note
                assert p_json["history"][0]["new_status"] == "responding"
                assert p_json["history"][0]["remarks"] == dispatch_note

                # Step 3: Fetch detail API again & switch to incident 2 (verifies distinct saved fields)
                detail1 = await client.get(f"/api/incidents/{inc1_id}", headers=headers)
                detail2 = await client.get(f"/api/incidents/{inc2_id}", headers=headers)
                assert detail1.status_code == 200 and detail2.status_code == 200
                assert detail1.json()["assigned_unit"] == "Nilambur Rapid squad B"
                assert detail1.json()["verification_notes"] == dispatch_note
                assert detail2.json()["assigned_unit"] == ""
                assert detail2.json()["verification_notes"] == ""

                # Step 4: Linked CameraTrapSubmission stayed synchronized in same transaction
                subs = await client.get("/api/wildlife/submissions", headers=headers)
                linked_sub = next(s for s in subs.json() if s["id"] == sub1["id"])
                assert linked_sub["review_status"] == "responding"
                assert linked_sub["review_notes"] == dispatch_note
                assert linked_sub["injury_status"] == "confirmed_injured_veterinary_alert"
                assert linked_sub["reviewed_by_name"] is not None

                # Step 5: Emergency veterinary alert was NOT duplicated on verified -> responding transition
                alerts = await client.get("/api/alerts", headers=headers)
                emg_alerts = [
                    a
                    for a in alerts.json()
                    if a["incident_id"] == inc1_id
                    and a["priority"] == "CRITICAL"
                    and "EMERGENCY VETERINARY ALERT:" in a["message"]
                ]
                assert len(emg_alerts) == 1

                # Step 6: Changing status WITHOUT a meaningful note (empty or generic text)
                # preserves existing verification_notes & linked review_notes while recording audit history
                patch_empty = await client.patch(
                    f"/api/incidents/{inc1_id}/status",
                    headers=headers,
                    json={
                        "status": "verified",
                        "assigned_unit": "Nilambur Rapid squad B",
                        "verification_notes": "",
                    },
                )
                assert patch_empty.status_code == 200
                pe_json = patch_empty.json()
                assert pe_json["status"] == "verified"
                assert pe_json["verification_notes"] == dispatch_note
                assert pe_json["history"][0]["new_status"] == "verified"
                assert "Status updated from responding to verified" in pe_json["history"][0]["remarks"]

                patch_generic = await client.patch(
                    f"/api/incidents/{inc1_id}/status",
                    headers=headers,
                    json={
                        "status": "responding",
                        "assigned_unit": "Nilambur Rapid squad B",
                        "verification_notes": "Officer set status to responding.",
                    },
                )
                assert patch_generic.status_code == 200
                pg_json = patch_generic.json()
                assert pg_json["status"] == "responding"
                assert pg_json["verification_notes"] == dispatch_note
                assert pg_json["history"][0]["remarks"] == "Officer set status to responding."

                subs_after_empty = await client.get("/api/wildlife/submissions", headers=headers)
                linked_after_empty = next(s for s in subs_after_empty.json() if s["id"] == sub1["id"])
                assert linked_after_empty["review_status"] == "responding"
                assert linked_after_empty["review_notes"] == dispatch_note

                # Also verify wildlife review endpoint preserves review_notes & verification_notes when blank/generic
                rev_empty = await client.patch(
                    f"/api/wildlife/submissions/{sub1['id']}/review",
                    headers=headers,
                    json={"review_status": "verified", "review_notes": "   "},
                )
                assert rev_empty.status_code == 200
                assert rev_empty.json()["review_notes"] == dispatch_note
                detail_preserved = await client.get(f"/api/incidents/{inc1_id}", headers=headers)
                assert detail_preserved.json()["verification_notes"] == dispatch_note

                # Step 7: Changing status WITH a new meaningful note updates both incident and linked submission
                new_meaningful = "Veterinary team arrived on site and sedated injured sambar deer."
                patch_meaningful = await client.patch(
                    f"/api/incidents/{inc1_id}/status",
                    headers=headers,
                    json={
                        "status": "resolved",
                        "assigned_unit": "Nilambur Rapid squad B",
                        "verification_notes": new_meaningful,
                    },
                )
                assert patch_meaningful.status_code == 200
                pm_json = patch_meaningful.json()
                assert pm_json["status"] == "resolved"
                assert pm_json["verification_notes"] == new_meaningful
                assert pm_json["history"][0]["remarks"] == new_meaningful

                subs_after_meaningful = await client.get("/api/wildlife/submissions", headers=headers)
                linked_after_meaningful = next(s for s in subs_after_meaningful.json() if s["id"] == sub1["id"])
                assert linked_after_meaningful["review_status"] == "resolved"
                assert linked_after_meaningful["review_notes"] == new_meaningful

        asyncio.run(_run())
    finally:
        engine.dispose()
        if TEST_DB_PATH.exists():
            TEST_DB_PATH.unlink()


def test_unified_dashboard_overview_real_data_filters_and_dedup():
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()
    try:
        Base.metadata.create_all(bind=engine)
        db = SessionLocal()
        try:
            seed_initial_data(db)
            from datetime import datetime, timezone
            from app.models.entities import CameraTrapSubmission, Incident, SatelliteComparison, SyncLog

            # Record a genuine firms_sync log entry (tests string/datetime serialization of last_successful_sync)
            db.add(
                SyncLog(
                    job_name="firms_sync",
                    status="success",
                    records_fetched=0,
                    new_incidents_created=0,
                    duplicates_skipped=0,
                    message="Official NASA FIRMS sync complete: 0 hotspots inside sectors.",
                    started_at=datetime(2026, 12, 8, 8, 0, tzinfo=timezone.utc),
                    completed_at=datetime(2026, 12, 8, 8, 0, 2, tzinfo=timezone.utc),
                )
            )

            # Seed real records across modules without fabricating hotspots or confidence
            # 1) Legacy SatelliteComparison with NULL review_status (must normalize to pending_review in API without mutating DB)
            comp_defor = SatelliteComparison(
                sector_id=1,
                baseline_scene_id="S2_BASE_1",
                current_scene_id="S2_CURR_1",
                baseline_date=datetime(2026, 10, 15, tzinfo=timezone.utc),
                current_date=datetime(2026, 11, 25, tzinfo=timezone.utc),
                analysis_task="deforestation",
                method="NDVI diff",
                model_configured=False,
                vegetation_loss_pct=3.4,
                loss_patches=2,
                review_status=None,
                summary="Deforestation comparison",
            )
            comp_land = SatelliteComparison(
                sector_id=3,
                baseline_scene_id="S2_LS_BASE",
                current_scene_id="S2_LS_CURR",
                baseline_date=datetime(2026, 10, 10, tzinfo=timezone.utc),
                current_date=datetime(2026, 11, 29, tzinfo=timezone.utc),
                analysis_task="landslide",
                method="Sentinel-2 + DEM",
                model_configured=False,
                vegetation_loss_pct=1.9,
                loss_patches=1,
                review_status="responding",
                summary="Landslide screening",
            )
            inc_land = Incident(
                incident_code="LND-REAL-001",
                title="Real Landslide Screening Sector 3",
                category="landslide",
                severity="high",
                status="responding",
                data_source="sentinel2_dem_screening",
                analysis_method="sentinel2_ndvi_swir_cop_dem_slope",
                is_demo=False,
                confidence=None,
                latitude=11.1245,
                longitude=76.4472,
                location_name="Silent Valley Buffer Zone",
                sector_id=3,
                detected_at=datetime(2026, 12, 1, 8, 0, tzinfo=timezone.utc),
            )
            db.add_all([comp_defor, comp_land, inc_land])
            db.commit()
            from sqlalchemy import text
            db.execute(
                text("UPDATE satellite_comparisons SET review_status = NULL WHERE id = :cid"),
                {"cid": comp_defor.id},
            )
            db.commit()

            # 2) Unpromoted camera-trap submission (incident_id=None) on station 1 (sector 2)
            sub_unpromoted = CameraTrapSubmission(
                station_id=1,
                source_type="camera_trap_upload",
                submission_kind="wildlife_sighting",
                filename="unpromoted_trap.png",
                file_path="/api/wildlife/media/unpromoted_trap.png",
                yolo_configured=False,
                model_status="MODEL_NOT_CONFIGURED",
                confidence=None,
                review_status="pending",
                summary="Unpromoted camera-trap capture",
            )
            db.add(sub_unpromoted)
            db.commit()
        finally:
            db.close()

        async def _run():
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                # 1. Authentication required (401 when unauthenticated)
                unauth = await client.get("/api/dashboard/overview")
                assert unauth.status_code == 401

                # Officer login (role="officer") should have access
                officer_login = await client.post(
                    "/api/auth/login",
                    json={"email": "ranger.ananya@forestvigil.in", "password": "Forest@123"},
                )
                assert officer_login.status_code == 200
                officer_hdr = {"Authorization": f"Bearer {officer_login.json()['access_token']}"}

                # Create 1 linked manual injured-animal incident via API (creates BOTH Incident and linked CameraTrapSubmission)
                inj_resp = await client.post(
                    "/api/wildlife/reports/manual",
                    headers=officer_hdr,
                    data={
                        "report_type": "injured_animal",
                        "title": "Real Injured Gaur Sector 2",
                        "species_category": "gaur",
                        "severity": "critical",
                        "latitude": "11.6921",
                        "longitude": "76.1408",
                        "location_name": "Wayanad Kurichiat Range",
                        "station_code": "CT-WYD-04",
                        "evidence_notes": "Limping gaur reported by beat patrol.",
                        "requires_immediate_attention": "true",
                    },
                )
                assert inj_resp.status_code == 201
                inj_sub = inj_resp.json()

                # Verify injured animal to generate CRITICAL veterinary alert
                rev_resp = await client.patch(
                    f"/api/wildlife/submissions/{inj_sub['id']}/review",
                    headers=officer_hdr,
                    json={"review_status": "verified", "requires_immediate_attention": True, "review_notes": "Vet alerted"},
                )
                assert rev_resp.status_code == 200

                # Default overview (include_demo=False)
                ov = await client.get("/api/dashboard/overview", headers=officer_hdr)
                assert ov.status_code == 200
                data = ov.json()

                # Real vs demo separation: only the 2 real incidents (LND-REAL-001 + Real Injured Gaur), 6 demo kept separate
                assert data["counts"]["total_incidents"] == 2
                assert data["demo_summary"]["total_demo_incidents"] == 6
                assert data["demo_summary"]["included_in_counts"] is False
                assert all(not r["is_demo"] for r in data["recent_incidents"])
                assert all(not a["is_demo"] for a in data["pending_alerts"])

                # NULL confidence is preserved as None / Unavailable (never 0 or 0%)
                gaur_item = next(r for r in data["recent_incidents"] if r["id"] == inj_sub["incident_id"])
                assert gaur_item["confidence"] is None
                assert gaur_item["confidence_available"] is False
                assert gaur_item["confidence_display"] == "Unavailable"

                # Zero FIRMS hotspots reported truthfully as 0 (never fabricated) + no secret leakage
                fire_mod = data["modules"]["forest_fire"]
                assert fire_mod["live_hotspots_count"] == 0
                assert fire_mod["total_hotspots_count"] == 0
                assert fire_mod["incidents_count"] == 0
                assert fire_mod["last_successful_sync"] is not None
                assert "NASA_FIRMS_MAP_KEY" not in str(data)

                # Deforestation comparisons counted separately from promoted incidents + NULL review_status normalized
                defor_mod = data["modules"]["deforestation"]
                assert defor_mod["comparisons_total"] == 1
                assert defor_mod["by_review_status"]["pending_review"] == 1
                assert defor_mod["promoted_incidents_count"] == 0

                # Confirm legacy DB row review_status remained NULL (display-only normalization)
                check_db = SessionLocal()
                try:
                    from app.models.entities import SatelliteComparison
                    raw_defor = check_db.query(SatelliteComparison).filter(SatelliteComparison.analysis_task == "deforestation").first()
                    assert raw_defor.review_status is None
                finally:
                    check_db.close()

                # Landslide comparisons + real landslide incident
                land_mod = data["modules"]["landslide"]
                assert land_mod["comparisons_total"] == 1
                assert land_mod["by_review_status"]["responding"] == 1
                assert land_mod["promoted_incidents_count"] == 1

                # Wildlife deduplication: 1 unpromoted capture -> 1 unique_tracked_cases (and injured submission NOT counted twice!)
                from app.ml.registry import MODEL_REGISTRY as _TEST_REG
                w_mod = data["modules"]["wildlife"]
                assert w_mod["camera_trap_uploads"] == 1
                assert w_mod["unpromoted_submissions_count"] == 1
                assert w_mod["unique_tracked_cases"] == 1
                expected_w_status = (
                    "TRAINED_MODEL_READY"
                    if _TEST_REG["WILDLIFE_SIGHTING"].is_configured()
                    else "MODEL_NOT_CONFIGURED"
                )
                assert w_mod["model_status"] == expected_w_status

                inj_mod = data["modules"]["animal_injury"]
                assert inj_mod["incidents_total"] == 1
                assert inj_mod["submissions_total"] == 1
                assert inj_mod["linked_submissions_count"] == 1
                assert inj_mod["unpromoted_submissions_count"] == 0
                assert inj_mod["unique_cases_total"] == 1  # NOT 2!
                assert inj_mod["by_status"]["verified"] == 1
                assert inj_mod["unread_critical_veterinary_alerts"] == 2

                # Filters: sector_id=3 shows only landslide incident
                sec3 = await client.get("/api/dashboard/overview?sector_id=3", headers=officer_hdr)
                assert sec3.status_code == 200
                assert sec3.json()["counts"]["total_incidents"] == 1
                assert sec3.json()["recent_incidents"][0]["category"] == "landslide"

                # Status & severity filters
                crit = await client.get("/api/dashboard/overview?severity=critical&status=verified", headers=officer_hdr)
                assert crit.status_code == 200
                assert crit.json()["counts"]["total_incidents"] == 1
                assert crit.json()["recent_incidents"][0]["id"] == inj_sub["incident_id"]

                # Date range filter (only Dec 1 landslide vs future range -> 0)
                dec1 = await client.get("/api/dashboard/overview?date_from=2026-12-01&date_to=2026-12-01", headers=officer_hdr)
                assert dec1.status_code == 200
                assert dec1.json()["counts"]["total_incidents"] == 1

                bad_dates = await client.get("/api/dashboard/overview?date_from=2026-12-10&date_to=2026-12-01", headers=officer_hdr)
                assert bad_dates.status_code == 422

                # include_demo=true includes the 6 seeded demo incidents
                with_demo = await client.get("/api/dashboard/overview?include_demo=true", headers=officer_hdr)
                assert with_demo.status_code == 200
                assert with_demo.json()["counts"]["total_incidents"] == 8
                assert with_demo.json()["demo_summary"]["included_in_counts"] is True

                # Existing endpoints still unchanged & legacy NULL radius_km handled cleanly
                check_sec_db = SessionLocal()
                try:
                    check_sec_db.execute(text("UPDATE forest_sectors SET radius_km = NULL WHERE id = 1"))
                    check_sec_db.commit()
                finally:
                    check_sec_db.close()

                sectors_res = await client.get("/api/monitoring/sectors", headers=officer_hdr)
                assert sectors_res.status_code == 200
                assert len(sectors_res.json()) >= 4
                assert sectors_res.json()[0]["radius_km"] == 25.0

                legacy_stats = await client.get("/api/dashboard/stats", headers=officer_hdr)
                assert legacy_stats.status_code == 200
                assert legacy_stats.json()["total_incidents"] >= 6

        asyncio.run(_run())
    finally:
        engine.dispose()
        if TEST_DB_PATH.exists():
            TEST_DB_PATH.unlink()


def test_integrated_fire_deforestation_and_landslide_14ch_models():
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()
    try:
        Base.metadata.create_all(bind=engine)
        db = SessionLocal()
        try:
            seed_initial_data(db)
        finally:
            db.close()

        project_root = Path(__file__).resolve().parent.parent.parent
        fire_test_imgs = sorted((project_root / "research" / "datasets" / "forest_fire" / "subset" / "images" / "test").glob("*.jpg"))
        defor_dir = project_root / "research" / "datasets" / "deforestation" / "Forest-Change-dataset" / "images" / "test"
        defor_a = sorted((defor_dir / "A").glob("*.png"))
        defor_b = sorted((defor_dir / "B").glob("*.png"))
        ls_h5 = sorted((project_root / "research" / "datasets" / "landslide" / "images" / "test").glob("image_*.h5"))
        assert fire_test_imgs and defor_a and defor_b and ls_h5

        async def _run():
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                login = await client.post(
                    "/api/auth/login",
                    json={"email": "officer@forestvigil.in", "password": "Forest@123"},
                )
                assert login.status_code == 200
                hdr = {"Authorization": f"Bearer {login.json()['access_token']}"}

                # 1. Forest Fire YOLOv8n via /api/analysis/fire (real test image, no auto-incident)
                fire_img = next((p for p in fire_test_imgs if "fire" in p.name.lower()), fire_test_imgs[0])
                fire_res = await client.post(
                    "/api/analysis/fire",
                    headers=hdr,
                    files={"file": (fire_img.name, io.BytesIO(fire_img.read_bytes()), "image/jpeg")},
                    data={"create_incident": "false"},
                )
                assert fire_res.status_code == 200
                fj = fire_res.json()
                assert fj["is_trained_dl_model"] is True
                assert fj["analysis_mode"] == "yolov8n_fire_smoke_prototype"
                assert fj["incident"] is None
                assert "inference_ms" in fj["metrics"]

                # 2. Deforestation ChangeUNet via /api/analysis/deforestation (real Before+After pair)
                defor_res = await client.post(
                    "/api/analysis/deforestation",
                    headers=hdr,
                    files={
                        "before_file": (defor_a[0].name, io.BytesIO(defor_a[0].read_bytes()), "image/png"),
                        "after_file": (defor_b[0].name, io.BytesIO(defor_b[0].read_bytes()), "image/png"),
                    },
                    data={"create_incident": "false"},
                )
                assert defor_res.status_code == 200
                dj = defor_res.json()
                assert dj["is_trained_dl_model"] is True
                assert dj["analysis_mode"] == "change_unet_bitemporal"
                assert dj["incident"] is None
                assert "canopy_loss_pct" in dj["metrics"]

                # 3. Landslide 14-channel LandslideUNet via /api/satellite/landslide/predict-patch
                ls_res = await client.post(
                    "/api/satellite/landslide/predict-patch",
                    headers=hdr,
                    files={"file": (ls_h5[0].name, io.BytesIO(ls_h5[0].read_bytes()), "application/octet-stream")},
                )
                assert ls_res.status_code == 200
                lj = ls_res.json()
                assert lj["model_configured"] is True
                assert lj["status"] == "INFERENCE_COMPLETED"
                assert lj["patch_shape"] == [14, 128, 128]
                assert lj["mask_shape"] == [128, 128]
                assert lj["incident_created"] is False

                # 4. Rejects 3-channel RGB fabrication on 14-channel endpoint
                bad_ls = await client.post(
                    "/api/satellite/landslide/predict-patch",
                    headers=hdr,
                    files={"file": ("rgb.png", io.BytesIO(_make_png_bytes()), "image/png")},
                )
                assert bad_ls.status_code == 422

        asyncio.run(_run())
    finally:
        engine.dispose()
        if TEST_DB_PATH.exists():
            TEST_DB_PATH.unlink()
