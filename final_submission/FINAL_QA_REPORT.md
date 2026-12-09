# ForestVigil AI – Final End-to-End QA & Project Audit Report

**Audit Date:** 2026-12-09  
**Workspace:** `C:\Users\divya\OneDrive\Desktop\FIOS`  
**Live Endpoints Verified:**
- Frontend: `http://127.0.0.1:5173`
- Backend: `http://127.0.0.1:8000`
- Swagger UI: `http://127.0.0.1:8000/docs`

> **Important Scope Notice:** This audit verifies software behavior, API integrations, RBAC security, and held-out benchmark evaluations on curated datasets. It does **not** claim production readiness or real-world field validation across live forest divisions.

---

## 1. Completed and Working Features

| Module / Area | Implementation & Operational Workflow | Status |
| :--- | :--- | :--- |
| **1. Forest Fire** | NASA FIRMS VIIRS NRT (`VIIRS_NOAA20_NRT`, `VIIRS_SNPP_NRT`) hotspot sync + `POST /api/analysis/fire` running isolated **YOLOv8n** (`fire`/`smoke`) with OpenCV HSV fallback. | **Working (Prototype)** |
| **2. Deforestation** | Sentinel-2 L2A STAC NDVI/NBR screening (`/api/satellite/deforestation/*`) + `POST /api/analysis/deforestation` running isolated **6-channel ChangeUNet** (`256×256` exact training preprocessing) with OpenCV ExG fallback. | **Working (Prototype)** |
| **3. Landslide** | Sentinel-2 NDVI/SWIR + Copernicus GLO-30 DEM slope + Open-Meteo rainfall screening (`/api/satellite/landslide/*`) + `POST /api/satellite/landslide/predict-patch` running isolated **14-channel LandslideUNet** (rejects 3-channel RGB fabrication with `422`); `/api/analysis/landslide` runs OpenCV RGB terrain-scar pre-screening. | **Working (Prototype)** |
| **4. Wildlife Sighting** | `POST /api/wildlife/detect` running isolated **YOLOv8n** (`deer`, `wild_boar`, `asian_elephant`, `leopard`, `tiger`) via persistent Python 3.11 worker (`5.9s` cold / `0.26s` warm), protected media (`/api/wildlife/media/*`), scaled UI bounding boxes, and officer Verify/Reject workflow. | **Working (Prototype)** |
| **5. Animal Injury / Hunting** | Manual officer/veterinary field reporting (`POST /api/wildlife/reports/manual`), photo triage (`POST /api/analysis/wildlife`, `confidence: null`), `IncidentDetailModal` response-unit & note preservation (`FLD-261207-D1B9` intact), and neutral anti-poaching reporting. | **Working (Manual / Triage)** |
| **Unified Dashboard, Map, Alerts & Reports** | `/api/dashboard/overview` (real vs. demo separation, `include_demo=false` default), `/api/map/incidents` GeoJSON, `/api/alerts*`, `/api/reports/*` (including `/export/csv`), JWT + RBAC (`admin`, `senior_ranger`, `officer`, `viewer`). | **Working** |

---

## 2. Test Results

- **Full Backend `pytest` Suite (`backend/.venv/Scripts/python.exe -m pytest tests -v --tb=short --durations=12`):**
  - **`10 passed in 33.43s`** (`0` failed, `0` skipped):
    - `tests/test_api.py::test_full_backend_workflow` (`10.86s`)
    - `tests/test_api.py::test_phase5_wildlife_pipeline_and_protection` (`1.53s`)
    - `tests/test_api.py::test_firms_deduplication_and_no_fake_hotspots` (`1.16s`)
    - `tests/test_api.py::test_sentinel2_deforestation_ndvi_and_review` (`1.41s`)
    - `tests/test_api.py::test_sentinel2_landslide_dem_rainfall_and_review` (`1.39s`)
    - `tests/test_api.py::test_incident_status_syncs_linked_wildlife_submission_and_preserves_notes` (`2.60s`)
    - `tests/test_api.py::test_unified_dashboard_overview_real_data_filters_and_dedup` (`1.44s`)
    - `tests/test_api.py::test_integrated_fire_deforestation_and_landslide_14ch_models` (`8.43s`)
    - `tests/test_wildlife_prototype.py::test_wildlife_model_unavailable_returns_honest_not_configured` (`1.35s`)
    - `tests/test_wildlife_prototype.py::test_wildlife_prototype_inference_filtering_authorization_and_workflow` (`2.55s`)
- **Frontend Production Build (`npm --prefix frontend run build`):**
  - **Passed** (`✓ 2202 modules transformed`, `✓ built in 5.61s`, exit code `0`).

---

## 3. Model Registry & Classification Status

Verified via `GET /api/detection/models` (`200 OK`):

| Registry Key / Workflow | Classification | Checkpoint / Engine |
| :--- | :--- | :--- |
| `FOREST_FIRE` | **Trained Model Configured** | `research/runs/forest_fire/weights/best.pt` (YOLOv8n, isolated Py 3.11) |
| `DEFORESTATION` | **Trained Model Configured** | `research/runs/deforestation/best.pt` (ChangeUNet, isolated Py 3.11) |
| `LANDSLIDE` | **Trained Model Configured** | `research/runs/landslide/best.pt` (14-ch LandslideUNet, isolated Py 3.11) |
| `WILDLIFE_SIGHTING` | **Trained Model Configured** | `research/runs/wildlife_expanded_600/weights/best.pt` (YOLOv8n, isolated Py 3.11) |
| Sentinel-2 FIRMS / NDVI / DEM | **Deterministic Screening** | NASA FIRMS VIIRS NRT, Planetary Computer STAC NDVI/SWIR, Copernicus DEM, Open-Meteo |
| `INJURED_ANIMAL` | **Model Not Configured / Manual** | `configured: false`; manual veterinary field reports & photo triage |
| `ANIMAL_HUNTING` | **Model Not Configured / Manual** | `configured: false`; neutral sensor & ranger field reporting |

---

## 4. Live API, RBAC & Route Verification Results (`127.0.0.1:8000` & `127.0.0.1:5173`)

- **Core Health & Docs:** `GET /api/health` -> `200`, `GET /docs` -> `200`, `GET /api/auth/me` -> `200`.
- **Trained Model Endpoints (Real Held-Out Test Inputs, No Auto-Incidents):**
  - `POST /api/analysis/fire`: `200` (`analysis_mode: "yolov8n_fire_smoke_prototype"`, `is_trained_dl_model: true`, `37.87 ms` inference).
  - `POST /api/analysis/deforestation`: `200` (`analysis_mode: "change_unet_bitemporal"`, `is_trained_dl_model: true`, `canopy_loss_pct: 6.72`, `107.28 ms` inference).
  - `POST /api/satellite/landslide/predict-patch` (`14×128×128` `.h5`): `200` (`patch_shape: [14, 128, 128]`, `mask_shape: [128, 128]`, `landslide_pct: 0.21`, `41.18 ms` inference); RGB `.png` -> `422`.
  - `POST /api/wildlife/detect` (`wcs_wild_boar_animals_0327_1645.jpg`): `201`, `4` detections, `Potential AI Detection — Pending Officer Verification`, `incident_id: null`.
- **Protected Media & RBAC:**
  - `/api/wildlife/media/*`: `401` unauthenticated, `200` authenticated officer.
  - `viewer` role (`temp.viewer@forestvigil.in`): `403 Forbidden` on `PUT /api/incidents/{id}`, `PATCH /api/incidents/{id}/status`, `PATCH /api/wildlife/submissions/{id}/review`, `PATCH /api/satellite/deforestation/comparisons/{id}/review`, and `PATCH /api/satellite/landslide/comparisons/{id}/review`.
- **Geospatial, Dashboard, Alerts, Map & Reports:**
  - `/api/satellite/firms`, `/sentinel2`, `/earth-engine`, `/observations`, `/comparisons`, `/api/monitoring/sectors`, `/camera-traps`, `/api/dashboard/stats`, `/api/reports/summary`, `/analytics`, `/export/csv`, `/api/alerts`, `/unread-count`, `/api/map/incidents`: **all `200 OK`**.
  - **Demo Isolation:** `/api/dashboard/overview` default `real_total = 7` (`included_in_counts: false`), `include_demo=true` -> `13`.
  - **Existing Record Preservation:** `FLD-261207-D1B9` intact (`status: responding`, `assigned_unit: Nilambur Rapid squad B`, verification notes preserved).
- **Frontend Routes (`http://127.0.0.1:5173`):** All 14 SPA routes (`/login`, `/dashboard`, `/monitoring`, `/fire-detection`, `/deforestation`, `/landslide`, `/wildlife`, `/animal-injury`, `/poaching-alerts`, `/map`, `/alerts`, `/history`, `/reports`, `/settings`) returned `200`.

---

## 5. Defects Discovered & Fixed in This Audit

1. **`GET /api/reports/export/csv` `500 Internal Server Error` (`backend/app/routers/reports.py`):**
   - **Cause:** `round(inc.confidence, 3)` raised `TypeError` when exporting real incidents with `confidence=None`.
   - **Fix:** Guarded with `round(inc.confidence, 3) if inc.confidence is not None else "Unavailable"` (plus `None` guards on `severity` and `status`). Verified `200 OK` live.
2. **Outdated Frontend Module Banner Labels (`FireDetectionPage.jsx`, `DeforestationPage.jsx`):**
   - **Cause:** Upload banners still described YOLOv8n Fire and ChangeUNet Deforestation as "Phase 1 / planned in Phase 3".
   - **Fix:** Updated banner titles/messages to accurately state active YOLOv8n / ChangeUNet prototype execution with OpenCV fallback and mandatory officer verification.

---

## 6. Exact Manual Demonstration Steps

1. Start Backend (`cd backend; .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000`) and Frontend (`cd frontend; npm run dev -- --host 127.0.0.1 --port 5173`).
2. Open `http://127.0.0.1:5173/login` and sign in as `officer@forestvigil.in` / `Forest@123`.
3. Inspect **Dashboard** (`/dashboard`): confirm real counts exclude demo data unless `Include Demo Data` is toggled.
4. Show **Forest Fire** (`/monitoring` FIRMS status + `/fire-detection` YOLOv8n upload).
5. Show **Deforestation** (`/deforestation` Sentinel-2 NDVI + dual-image ChangeUNet upload) and **Landslide** (`/landslide` Sentinel-2 + DEM + rainfall screening).
6. Show **Wildlife Monitoring** (`/wildlife`): upload `wcs_wild_boar_animals_0327_1645.jpg` (4 detections + scaled boxes) and `wcs_empty_animals_0326_0073.jpg` (0 false positives), then verify/reject in **Review Queue**.
7. Show **Animal Injury Triage** (`/animal-injury`), **Alerts** (`/alerts`), **Map** (`/map`), and **Reports** (`/reports` CSV export).

---

## 7. Remaining Limitations & Conclusion

- **Conclusion:** **Prototype Complete** (end-to-end software, ML worker isolation, RBAC security, and all 4 trained research prototypes verified; **not production-ready**).
- **Issues Requiring Further Work:**
  1. **Animal Injury ML Dataset:** No genuinely labelled injured-vs-non-injured wildlife dataset is available; `INJURED_ANIMAL` remains manual-only (`MODEL_NOT_CONFIGURED`).
  2. **Model Generalization & Field Validation:** `wildlife_expanded_600` (`leopard` 20 images, dark `deer` recall `0.4583`), `forest_fire` (`1,200` subset), `deforestation` (`270` RGB pairs), and `landslide` (`800` patches) require larger regional datasets and field validation before operational reliance.
  3. **Live Browser Visual Check:** Chrome DevTools MCP was unavailable during QA; run the manual browser checklist above in Chrome to confirm visual rendering.
  4. **Production Hosting:** Vercel hosts the React SPA frontend; the FastAPI + isolated PyTorch GPU backend requires a separate server/container host.
