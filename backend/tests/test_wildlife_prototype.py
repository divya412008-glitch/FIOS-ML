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

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings
from app.core.seed import seed_initial_data
from app.database.session import Base, SessionLocal, engine
from app.main import app
from app.ml.registry import MODEL_REGISTRY
from app.ml.wildlife import detector as w_det
from app.models.entities import Alert, Incident


def _make_png_bytes(bgr_color=(28, 72, 34)) -> bytes:
    img = np.zeros((240, 320, 3), dtype=np.uint8)
    img[:] = bgr_color
    ok, buf = cv2.imencode(".png", img)
    assert ok
    return buf.tobytes()


def _find_sample_test_image(prefix: str) -> Path:
    test_dir = PROJECT_ROOT / "research" / "datasets" / "expanded_600" / "images" / "test"
    matches = sorted(test_dir.glob(f"{prefix}*.jpg"))
    assert matches, f"No test image starting with {prefix} found in {test_dir}"
    return matches[0]


def test_wildlife_model_unavailable_returns_honest_not_configured(monkeypatch):
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()
    try:
        Base.metadata.create_all(bind=engine)
        db = SessionLocal()
        try:
            seed_initial_data(db)
        finally:
            db.close()

        monkeypatch.setattr(settings, "WILDLIFE_YOLO_WEIGHTS_PATH", "research/does_not_exist/best.pt")
        monkeypatch.setattr(w_det, "_ultralytics_available", lambda: False)

        async def _run():
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                login_res = await client.post(
                    "/api/auth/login",
                    json={"email": "officer@forestvigil.in", "password": "Forest@123"},
                )
                assert login_res.status_code == 200
                headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

                status_res = await client.get("/api/wildlife/status", headers=headers)
                assert status_res.status_code == 200
                st = status_res.json()
                assert st["yolo_configured"] is False
                assert st["model_status"] == "MODEL_NOT_CONFIGURED"
                assert st["confidence_threshold"] == 0.40

                res = await client.post(
                    "/api/wildlife/detect",
                    headers=headers,
                    files={"file": ("unavail.png", io.BytesIO(_make_png_bytes()), "image/png")},
                )
                assert res.status_code == 201
                body = res.json()
                assert body["yolo_configured"] is False
                assert body["model_status"] == "MODEL_NOT_CONFIGURED"
                assert body["detected_species"] is None
                assert body["confidence"] is None
                assert body["detections"] == []
                assert body["incident_id"] is None

                analyze_res = await client.post(
                    "/api/detection/analyze",
                    headers=headers,
                    files={"file": ("unavail_analyze.png", io.BytesIO(_make_png_bytes()), "image/png")},
                    data={"category": "WILDLIFE_SIGHTING"},
                )
                assert analyze_res.status_code == 200
                aj = analyze_res.json()
                assert aj["model_configured"] is False
                assert aj["status"] == "model_not_configured"
                assert aj["prediction"] is None
                assert aj["confidence_score"] is None
                assert aj["incident_created"] is False

        asyncio.run(_run())
    finally:
        engine.dispose()
        if TEST_DB_PATH.exists():
            TEST_DB_PATH.unlink()


def test_wildlife_prototype_inference_filtering_authorization_and_workflow(monkeypatch):
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()
    try:
        Base.metadata.create_all(bind=engine)
        db = SessionLocal()
        try:
            seed_initial_data(db)
        finally:
            db.close()

        # Verify the real prototype checkpoint & isolated venv are detected
        wildlife_model = MODEL_REGISTRY["WILDLIFE_SIGHTING"]
        assert wildlife_model.is_configured() is True
        assert wildlife_model.runtime_mode() == "isolated_ml_venv"

        tiger_img = _find_sample_test_image("wcs_tiger_")
        empty_img = _find_sample_test_image("wcs_empty_")

        async def _run():
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                # Login as Forest Officer (officer role) and Admin
                officer_login = await client.post(
                    "/api/auth/login",
                    json={"email": "ranger.ananya@forestvigil.in", "password": "Forest@123"},
                )
                assert officer_login.status_code == 200
                officer_headers = {"Authorization": f"Bearer {officer_login.json()['access_token']}"}

                # Register an unauthorized viewer account
                viewer_reg = await client.post(
                    "/api/auth/register",
                    json={
                        "full_name": "Readonly Viewer",
                        "email": "viewer.test@forestvigil.in",
                        "password": "Password123!",
                        "role": "viewer",
                    },
                )
                assert viewer_reg.status_code == 201
                viewer_headers = {"Authorization": f"Bearer {viewer_reg.json()['access_token']}"}

                # 1. Invalid image uploads rejected cleanly
                bad_bytes = await client.post(
                    "/api/wildlife/detect",
                    headers=officer_headers,
                    files={"file": ("corrupt.jpg", io.BytesIO(b"not-a-valid-jpeg"), "image/jpeg")},
                )
                assert bad_bytes.status_code == 400

                bad_ext = await client.post(
                    "/api/wildlife/detect",
                    headers=officer_headers,
                    files={"file": ("script.txt", io.BytesIO(b"hello"), "text/plain")},
                )
                assert bad_ext.status_code == 400

                # 2. Valid image via REAL isolated YOLOv8n prototype checkpoint (conf=0.40)
                before_inc_count = len((await client.get("/api/incidents", headers=officer_headers)).json())
                tiger_res = await client.post(
                    "/api/wildlife/detect",
                    headers=officer_headers,
                    files={"file": (tiger_img.name, io.BytesIO(tiger_img.read_bytes()), "image/jpeg")},
                    data={"station_code": "CT-WYD-04", "officer_notes": "Held-out tiger frame check"},
                )
                assert tiger_res.status_code == 201
                tiger_sub = tiger_res.json()
                assert tiger_sub["yolo_configured"] is True
                assert tiger_sub["model_status"] == "INFERENCE_COMPLETED"
                assert tiger_sub["verification_status"] == "Potential AI Detection — Pending Officer Verification"
                assert tiger_sub["review_status"] == "pending"
                assert tiger_sub["incident_id"] is None
                assert tiger_sub["injury_status"] == "not_evaluated"
                assert tiger_sub["hunting_flag"] is False
                assert len(tiger_sub["detections"]) >= 1
                top_det = tiger_sub["detections"][0]
                assert top_det["raw_label"] == "tiger"
                assert top_det["category"] == "tiger"
                assert 0.40 <= top_det["confidence"] <= 1.0
                assert len(top_det["bbox_xyxy"]) == 4
                assert tiger_sub["annotated_file_path"]

                # Predictions on /detect did NOT create any incident automatically
                after_inc_count = len((await client.get("/api/incidents", headers=officer_headers)).json())
                assert after_inc_count == before_inc_count

                # 3. No-detection image (real empty camera-trap frame)
                empty_res = await client.post(
                    "/api/wildlife/detect",
                    headers=officer_headers,
                    files={"file": (empty_img.name, io.BytesIO(empty_img.read_bytes()), "image/jpeg")},
                )
                assert empty_res.status_code == 201
                empty_sub = empty_res.json()
                assert empty_sub["yolo_configured"] is True
                assert empty_sub["model_status"] == "INFERENCE_COMPLETED"
                assert empty_sub["detections"] == []
                assert empty_sub["detected_species"] is None
                assert empty_sub["confidence"] is None
                assert empty_sub["annotated_file_path"] is None
                assert empty_sub["incident_id"] is None

                # 4. Multiple detections & confidence threshold filtering
                sample_png = _make_png_bytes()
                orig_runtime = w_det._ultralytics_available
                monkeypatch.setattr(w_det, "_ultralytics_available", lambda: True)

                class _Box:
                    def __init__(self, cid, cf, xyxy):
                        self.cls = [cid]
                        self.conf = [cf]
                        self.xyxy = [xyxy]

                class _Res:
                    names = {0: "deer", 1: "wild_boar", 2: "asian_elephant"}
                    boxes = [
                        _Box(2, 0.88, [10.0, 15.0, 120.0, 140.0]),
                        _Box(0, 0.52, [130.0, 20.0, 210.0, 130.0]),
                        _Box(1, 0.31, [220.0, 30.0, 290.0, 120.0]),
                    ]

                class _FakeMultiYolo:
                    def predict(self, source, conf=0.40, verbose=False):
                        return [_Res()]

                monkeypatch.setattr(w_det, "_load_yolo_model", lambda p: _FakeMultiYolo())

                # Default threshold 0.40 filters out 0.31 wild_boar, keeps 2 detections
                multi_040 = await client.post(
                    "/api/wildlife/detect",
                    headers=officer_headers,
                    files={"file": ("multi_040.png", io.BytesIO(sample_png), "image/png")},
                )
                assert multi_040.status_code == 201
                dets_040 = multi_040.json()["detections"]
                assert len(dets_040) == 2
                assert [d["raw_label"] for d in dets_040] == ["asian_elephant", "deer"]
                assert multi_040.json()["detected_species"] == "elephant"
                assert multi_040.json()["confidence"] == 0.88

                # Higher threshold 0.70 keeps ONLY 0.88 asian_elephant
                multi_070 = await client.post(
                    "/api/wildlife/detect",
                    headers=officer_headers,
                    files={"file": ("multi_070.png", io.BytesIO(sample_png), "image/png")},
                    data={"confidence_threshold": "0.70"},
                )
                assert multi_070.status_code == 201
                dets_070 = multi_070.json()["detections"]
                assert len(dets_070) == 1
                assert dets_070[0]["raw_label"] == "asian_elephant"
                assert dets_070[0]["confidence"] == 0.88

                # 5. Even upload with create_incident=true stays pending (NEVER verified or high severity)
                upload_pending = await client.post(
                    "/api/wildlife/camera-trap/upload",
                    headers=officer_headers,
                    files={"file": ("upload_pending.png", io.BytesIO(sample_png), "image/png")},
                    data={"station_code": "CT-WYD-04", "submission_kind": "wildlife_sighting", "create_incident": "true"},
                )
                assert upload_pending.status_code == 201
                up_body = upload_pending.json()
                assert up_body["review_status"] == "pending"
                assert up_body["verification_status"] == "Potential AI Detection — Pending Officer Verification"
                assert up_body["incident_id"] is not None

                linked_inc = (
                    await client.get(f"/api/incidents/{up_body['incident_id']}", headers=officer_headers)
                ).json()
                assert linked_inc["status"] == "pending"
                assert linked_inc["severity"] == "medium"

                monkeypatch.setattr(w_det, "_ultralytics_available", orig_runtime)

                # 6. Unauthorized users cannot verify or reject predictions (401 / 403)
                unauth_rev = await client.patch(
                    f"/api/wildlife/submissions/{tiger_sub['id']}/review",
                    json={"review_status": "verified", "review_notes": "Unauthenticated attempt"},
                )
                assert unauth_rev.status_code == 401

                viewer_rev = await client.patch(
                    f"/api/wildlife/submissions/{tiger_sub['id']}/review",
                    headers=viewer_headers,
                    json={"review_status": "verified", "review_notes": "Viewer attempt"},
                )
                assert viewer_rev.status_code == 403

                viewer_inc_patch = await client.patch(
                    f"/api/incidents/{up_body['incident_id']}/status",
                    headers=viewer_headers,
                    json={"status": "verified", "remarks": "Viewer status override attempt"},
                )
                assert viewer_inc_patch.status_code == 403

                # 7. Authorized Forest Officer verifies the tiger prediction & rejects false-alarm check
                ok_verify = await client.patch(
                    f"/api/wildlife/submissions/{tiger_sub['id']}/review",
                    headers=officer_headers,
                    json={
                        "review_status": "verified",
                        "review_notes": "Confirmed adult tiger movement on camera trap CT-WYD-04.",
                        "assigned_unit": "Wayanad Patrol Alpha",
                    },
                )
                assert ok_verify.status_code == 200
                verified_sub = ok_verify.json()
                assert verified_sub["review_status"] == "verified"
                assert verified_sub["verification_status"] == "Officer Reviewed (verified)"
                assert verified_sub["incident_id"] is not None

                ok_reject = await client.patch(
                    f"/api/wildlife/submissions/{empty_sub['id']}/review",
                    headers=officer_headers,
                    json={"review_status": "rejected", "review_notes": "Empty background verified manually."},
                )
                assert ok_reject.status_code == 200
                assert ok_reject.json()["review_status"] == "rejected"

                # Verify zero emergency critical alerts created from plain wildlife_sighting prediction
                check_db = SessionLocal()
                try:
                    tiger_inc = check_db.query(Incident).filter(Incident.id == verified_sub["incident_id"]).first()
                    assert tiger_inc is not None
                    assert tiger_inc.status == "verified"
                    assert tiger_inc.severity == "medium"
                    vet_alerts = (
                        check_db.query(Alert)
                        .filter(Alert.incident_id == verified_sub["incident_id"], Alert.priority == "CRITICAL")
                        .all()
                    )
                    assert len(vet_alerts) == 0
                finally:
                    check_db.close()

        asyncio.run(_run())
    finally:
        engine.dispose()
        if TEST_DB_PATH.exists():
            TEST_DB_PATH.unlink()
