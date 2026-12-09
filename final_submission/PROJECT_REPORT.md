# ForestVigil AI – Intelligent Forest Surveillance and Emergency Detection System

**Project Type:** Final Technical Project Report (Internship / Capstone Review)  
**Date:** December 2026  
**Status:** Controlled Prototype & Full-Stack Implementation (Not Production-Deployed)  
**Target Environment:** Local FastAPI + React SPA + Isolated Python 3.11 PyTorch/YOLOv8n ML Worker

---

## Abstract

ForestVigil AI is an officer-in-the-loop forest surveillance and emergency response platform built to unify five operational monitoring workflows—**Forest Fire Detection**, **Deforestation Screening**, **Landslide Screening**, **Wildlife Sighting**, and **Animal Injury Triage**—under a single command dashboard. The system combines real geospatial feeds (NASA FIRMS VIIRS near-real-time thermal hotspots, Microsoft Planetary Computer Sentinel-2 L2A imagery, Copernicus DEM slope data, and Open-Meteo rainfall records) with OpenCV spectral/terrain pre-screening and a genuinely trained **YOLOv8n** wildlife detection research prototype.

To maintain strict dependency isolation between the Python 3.14 FastAPI backend and PyTorch CUDA 13.2 (`torch 2.12.0+cu132`, `ultralytics 8.4.230`), wildlife inference runs inside a dedicated persistent Python 3.11 worker process (`research/.venv-ml`), achieving **5.9 seconds** cold-start first inference and **0.26 seconds** warm inference on an NVIDIA GeForce RTX 3050 6GB Laptop GPU. Trained on **589** strict-Asian camera-trap images from LILA BC (SWG & WCS Camera Traps), the YOLOv8n prototype achieved **0.8166 mAP50**, **0.5837 mAP50-95**, **0.8133 Precision**, and **0.7185 Recall** across **90** held-out test images (`0/7` empty-frame false positives). All AI detections require Forest Officer verification before incident promotion, and unavailable models or missing external feeds are reported honestly without fabricated predictions or confidence scores.

---

## 1. Introduction and Motivation

Forest divisions protect large, fragmented landscapes under high operational pressure from wildfires, illegal canopy clearing, monsoon-triggered landslides, wildlife movement near human settlements, and injured animals requiring rapid veterinary intervention. Existing workflows often rely on disconnected portals—separate satellite viewers, manual spreadsheets, and unindexed camera-trap SD cards—creating delays between detection and field dispatch.

ForestVigil AI addresses this fragmentation while respecting real scientific boundaries:
- Optical satellites (such as Sentinel-2 with ~5-day revisit) are **periodic**, not continuous live video.
- Object detection on a camera-trap frame identifies potential wildlife species, **not** animal injury or illegal hunting/poaching intent.
- Demo records must remain strictly isolated from genuine operational metrics.

---

## 2. Problem Statement

Forest rangers and divisional officers lack a unified, role-secured command platform that:
1. Consolidates satellite thermal hotspots, optical vegetation/terrain comparisons, camera-trap sightings, and veterinary injury reports in one place.
2. Separates unverified AI suggestions from confirmed field incidents through officer-in-the-loop review.
3. Reports zero observations, missing API keys, and unconfigured ML models honestly instead of generating placeholder alerts or synthetic confidence scores.

---

## 3. Objectives

- **Unified Five-Module Architecture:** Build dedicated interfaces and backend services for Forest Fire, Deforestation, Landslide, Wildlife Sighting, and Animal Injury Triage.
- **Real External Data Integration:** Connect NASA FIRMS VIIRS, Sentinel-2 L2A STAC, Copernicus DEM, and Open-Meteo rainfall APIs with sector-level deduplication.
- **Genuine Wildlife ML Prototype:** Curate a strict-Asian camera-trap dataset, train a YOLOv8n model on consumer GPU hardware (RTX 3050 6GB), and evaluate strictly on an isolated held-out test split.
- **Isolated Runtime & Stability:** Execute PyTorch/Ultralytics inside Python 3.11 (`research/.venv-ml`) without breaking the Python 3.14 backend, using a persistent worker for cold-start robustness.
- **Security & Auditability:** Enforce JWT authentication, bcrypt password hashing, RBAC (`admin`, `senior_ranger`, `officer`, `viewer`), protected media endpoints, and immutable `incident_history` logs.

---

## 4. Existing System vs. Proposed System

| Aspect | Existing / Fragmented Workflow | Proposed ForestVigil AI System |
| :--- | :--- | :--- |
| **Data Aggregation** | Separate tools for fire, GIS, and camera traps | Unified `/api/dashboard/overview` + GeoJSON map |
| **AI & Screening** | Often black-box or unverified alerts | Honest Phase-1 CV/STAC screening + YOLOv8n marked `Potential AI Detection – Pending Officer Verification` |
| **Demo vs. Live Data** | Demo records mixed into operational counts | `is_demo` flag excluded by default (`include_demo=false`) |
| **Media Security** | Public static image URLs | JWT-authenticated `/api/wildlife/media/{filename}` served as Blob URLs |
| **Incident Notes** | Status changes overwrite field notes | Meaningful `verification_notes` preserved when status changes without new remarks |

---

## 5. System Architecture

ForestVigil AI follows a four-tier architecture (see [01_system_architecture.png](diagrams/01_system_architecture.png)):
1. **Frontend SPA (`frontend/`):** React 18, Vite 5, Tailwind CSS, Leaflet interactive maps, and Recharts analytics communicating via `/api/*` and `/ws/live`.
2. **Backend API (`backend/`):** FastAPI (`Python 3.14.3`) with SQLAlchemy ORM, APScheduler background sync (`sync_engine`), WebSocket broadcast manager, and RBAC dependencies.
3. **Isolated ML Worker (`backend/app/ml/wildlife/worker.py` + `research/.venv-ml`):** Persistent `--serve` subprocess running Python 3.11.9, PyTorch `2.12.0+cu132`, and Ultralytics `8.4.230` over JSON-lines stdin/stdout IPC.
4. **Storage & External Providers:** SQLite (`forestvigil.db`) / PostgreSQL-compatible schema (13 tables), protected local media storage, and external APIs (NASA FIRMS, Planetary Computer STAC, Copernicus DEM, Open-Meteo).

---

## 6. Five Monitoring Modules

1. **Forest Fire Detection (`/fire-detection`, `/monitoring`):**
   - **Live Satellite:** Polls NASA FIRMS VIIRS (`VIIRS_NOAA20_NRT`, `VIIRS_SNPP_NRT`), deduplicates hotspots within sector radius, computes Fire Radiative Power (FRP) severity, and preserves `null` numeric confidence if FIRMS provides categorical labels.
   - **Image Screening:** `POST /api/analysis/fire` runs OpenCV HSV flame-hue and low-saturation smoke segmentation (`is_trained_dl_model: false`).
2. **Deforestation Screening (`/deforestation`):**
   - Queries Planetary Computer Sentinel-2 L2A STAC scenes, computes before/after NDVI and NBR vegetation-loss deltas, and persists `SatelliteComparison` records for officer review (`potential_deforestation_verified`, `escalated_field_check`, `false_positive`).
3. **Landslide Screening (`/landslide`):**
   - Combines Sentinel-2 optical scene comparisons with Copernicus DEM slope screening and Open-Meteo rainfall context (`is_trained_dl_model: false`), plus an OpenCV terrain-scar pre-screener (`POST /api/analysis/landslide`).
4. **Wildlife Sighting (`/wildlife`):**
   - Accepts camera-trap uploads (`POST /api/wildlife/detect`) into `protected_uploads/wildlife/`, runs the 5-class YOLOv8n prototype (`conf >= 0.40`), renders proportional scaled bounding-box overlays, and requires officer `Verify` or `Reject` before incident creation.
5. **Animal Injury Triage (`/animal-injury`, `/wildlife` Tab 2):**
   - Logs manual field reports (`POST /api/wildlife/reports/manual`) and photo triage evidence (`POST /api/analysis/wildlife` with `focus="injured_animal"`, returning `confidence: null` and `MODEL_NOT_CONFIGURED`). Verified urgent cases dispatch critical veterinary alerts and track assigned response units via `IncidentDetailModal`.

---

## 7. Technologies and Tools Used

- **Frontend:** React `18.3.1`, React Router `6.28.0`, Vite `5.4.11`, Tailwind CSS `3.4.15`, Leaflet `1.9.4`, Recharts `2.13.3`, Lucide React `0.460.0`.
- **Backend:** FastAPI `>=0.115.0`, Uvicorn, SQLAlchemy `>=2.0.35`, Pydantic v2, PyJWT, bcrypt, OpenCV (`opencv-python-headless`), Pillow, httpx, pytest.
- **ML Training & Inference:** Python `3.11.9`, PyTorch `2.12.0+cu132`, torchvision `0.27.0+cu132`, Ultralytics `8.4.230` (YOLOv8n), NVIDIA GeForce RTX 3050 6GB Laptop GPU (Driver `596.08`).

---

## 8. Data Sources and Wildlife Dataset Preparation

- **Sources & Licensing:** LILA BC **SWG Camera Traps** and **WCS Camera Traps** (both released under **CDLA-Permissive-1.0**).
- **Strict Asian-Only Curation (`research/datasets/expanded_600/`):**
  - Total verified images: **589** (`412` train, `87` validation, `90` held-out test).
  - Class distribution: `deer` (`150`, Sambar + Muntjac), `wild_boar` (`150`), `asian_elephant` (`110`), `tiger` (`109`), `leopard` (`20`, Lao only—African leopards excluded), and `empty` background frames (`50`).
  - **Split Isolation:** Sequence-grouped splits with **0** filename overlap, **0** SHA-256 hash overlap, and **0** `(source_dataset, seq_id)` overlap across `train`, `val`, and `test`.

---

## 9. Wildlife Model Training Methodology & YOLOv8n Architecture

- **Architecture:** Ultralytics **YOLOv8n** (`73` layers, `3,133,679` parameters, `8.6 GFLOPs`) initialized from official `yolov8n.pt` pretrained weights (`research/weights/yolov8n.pt`).
- **Training Configuration (`research/runs/wildlife_expanded_600/args.yaml`):**
  - `imgsz=640`, `batch=4`, `epochs=70` (early stopping `patience=12`, stopped at epoch `42` in `1466.07s`), `amp=True`, `workers=0`, `cache=False`, `device=0`, `seed=42`, `deterministic=True`.
- **Hardware Safety:** Tuned specifically for 6 GB VRAM and 16 GB system RAM.

---

## 10. Training and Held-Out Test Results

Evaluated strictly on the **90-image held-out test split** (`83` wildlife frames / `91` boxes + `7` empty frames) using `research/runs/wildlife_expanded_600/weights/best.pt` (SHA-256: `df9e3dd1c271df69a98f289786824f45b42278d00ebb82f41ecf0cbb5d996b38`):

| Class | Test Images | Test Boxes | Precision | Recall | mAP50 | mAP50-95 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `0: deer` | 23 | 24 | 0.9102 | 0.4583 | 0.7154 | 0.5180 |
| `1: wild_boar` | 23 | 29 | 0.8176 | 0.6552 | 0.8287 | 0.6688 |
| `2: asian_elephant` | 17 | 18 | 0.8296 | 0.8123 | 0.8668 | 0.5631 |
| `3: leopard` | 3 | 3 | 0.6349 | 0.6667 | 0.6849 | 0.5772 |
| `4: tiger` | 17 | 17 | 0.8743 | 1.0000 | 0.9875 | 0.5912 |
| **Overall** | **90** | **91** | **0.8133** | **0.7185** | **0.8166** | **0.5837** |

- **Empty Background Check:** `0/7` false positives at `conf >= 0.25` and `conf >= 0.40`.
- **Peak F1:** `0.74` at confidence threshold `0.594`.
- **Inference Speed:** `6.46 ms/image` GPU inference during evaluation; via backend persistent worker: `5.9s` first cold-start call and `0.26s` warm inference.

---

## 11. Database and API Design

- **Database Schema (`backend/app/models/entities.py`):** 13 SQLAlchemy tables (`users`, `revoked_tokens`, `forest_sectors`, `camera_trap_stations`, `incidents`, `alerts`, `uploaded_images`, `incident_history`, `sync_logs`, `satellite_observations`, `satellite_comparisons`, `camera_trap_submissions`, `fire_hotspots`). See [04_database_er_overview.png](diagrams/04_database_er_overview.png).
- **Key API Groups:** `/api/auth/*`, `/api/dashboard/overview`, `/api/monitoring/*`, `/api/satellite/*`, `/api/wildlife/*`, `/api/analysis/*`, `/api/incidents/*`, `/api/alerts/*`, `/api/map/incidents`, and `/ws/live`.

---

## 12. Authentication and Role-Based Access Control (RBAC)

- **Authentication:** JWT HS256 bearer tokens with `revoked_tokens` logout revocation and `bcrypt` password hashes.
- **RBAC Enforcement:**
  - `admin`, `senior_ranger`, `officer`: Can verify/reject/update incident statuses (`PATCH /api/incidents/{id}/status`, `PUT /api/incidents/{id}`), review wildlife detections (`PATCH /api/wildlife/submissions/{id}/review`), and review satellite comparisons (`PATCH /api/satellite/{deforestation,landslide}/comparisons/{id}/review`).
  - `admin`, `senior_ranger`: Can delete incidents, create/update forest sectors, and update automation schedules.
  - `viewer`: Read-only access; receives `403 Forbidden` on all review and incident-mutation endpoints.
- **Protected Media:** `/api/wildlife/media/{filename}` returns `401 Unauthorized` without a valid officer token.

---

## 13. Testing and Verification Results

- **Backend Automated Suite:** `9 / 9 passed in 24.01s` (`tests/test_api.py` + `tests/test_wildlife_prototype.py`).
- **Frontend Production Build:** `npm --prefix frontend run build` passed (`2,202` modules, `6.20s`).
- **Live Endpoint & RBAC Verification:** `GET /api/health` (`200`), `GET /api/dashboard/overview` (`200`), all 10 SPA routes (`200`), and `viewer` RBAC (`403` across all 5 review/edit endpoints) verified.
- **Data Integrity Check:** Incident `FLD-261207-D1B9` preserved (`responding`, `Nilambur Rapid squad B`, meaningful verification note intact).

---

## 14. Limitations and Future Enhancements

- **Current Limitations:**
  1. Wildlife YOLOv8n is a **research prototype** (not production-ready): `leopard` has only `20` Asian images (`3` test), and `deer` recall (`0.4583`) drops in dark/occluded frames.
  2. **Indian Gaur** and **Sloth Bear** are unsupported in the 5-class checkpoint.
  3. **Forest Fire, Deforestation, Landslide, and Animal Injury** use OpenCV/STAC/DEM screening and manual reports (`is_trained_dl_model: false`); dedicated DL weights are not yet trained.
  4. Live Chrome visual testing could not be automated (Chrome DevTools remote debugging was unavailable during QA).
  5. Vercel hosts the React SPA frontend; the FastAPI + PyTorch GPU backend requires a separate container/VM/GPU host.
- **Future Enhancements:** Expand Asian leopard and low-light deer datasets; train dedicated Fire/Deforestation/Landslide/Injury deep-learning models; deploy FastAPI + GPU worker to a dedicated cloud/container host connected via `VITE_API_BASE_URL`.

---

## 15. Conclusion and References

ForestVigil AI successfully integrates multi-source geospatial monitoring, manual emergency triage, RBAC security, and an isolated YOLOv8n wildlife detection prototype into one cohesive application. Every scientific limitation is surfaced transparently to prevent false operational confidence.

**References:**
1. LILA BC – SWG Camera Traps 2018–2020 (CDLA-Permissive-1.0): https://lila.science/datasets/swg-camera-traps/
2. LILA BC – WCS Camera Traps (CDLA-Permissive-1.0): https://lila.science/datasets/wcscameratraps
3. Ultralytics YOLOv8 Documentation: https://docs.ultralytics.com/
4. NASA FIRMS (Fire Information for Resource Management System): https://firms.modaps.eosdis.nasa.gov/
5. Microsoft Planetary Computer Sentinel-2 L2A STAC API: https://planetarycomputer.microsoft.com/
