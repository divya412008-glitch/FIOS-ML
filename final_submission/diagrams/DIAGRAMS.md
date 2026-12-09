# ForestVigil AI – Architecture & Workflow Diagrams

All diagrams below are rendered as high-resolution PNG files in `final_submission/diagrams/` and match the verified implementation.

## 1. System Architecture
- **Image:** [01_system_architecture.png](01_system_architecture.png)
- **Summary:** Shows the React 18 SPA frontend, FastAPI Python 3.14 backend, persistent isolated Python 3.11 YOLOv8n worker (`research/.venv-ml`), 13-table SQLite/PostgreSQL database, protected media storage, and external providers (NASA FIRMS, Planetary Computer STAC, Copernicus DEM, Open-Meteo).

```mermaid
flowchart TB
  FE["React 18 + Vite SPA (Leaflet, Recharts, ProtectedImage)"] -->|"HTTPS / REST / WS (/ws/live)"| BE["FastAPI Backend (Python 3.14, RBAC, APScheduler)"]
  BE <-->|"JSON-Lines IPC (--serve)"| ML["Isolated ML Worker (Python 3.11 .venv-ml, YOLOv8n best.pt)"]
  BE --> DB["SQLAlchemy ORM (13 Tables: SQLite / PostgreSQL)"]
  BE --> FS["Media & Protected Storage (/uploads, protected_uploads/wildlife)"]
  BE --> EXT["External APIs (NASA FIRMS, Sentinel-2 STAC, DEM, Open-Meteo)"]
```

## 2. End-to-End Data Flow
- **Image:** [02_end_to_end_data_flow.png](02_end_to_end_data_flow.png)
- **Summary:** Illustrates how all five modules ingest data, apply honest screening or YOLOv8n prototype inference, pass through the Officer Verification Gate, and feed the Unified Dashboard, GeoJSON Map, and Alerts.

## 3. Wildlife AI Detection & Officer Verification Workflow
- **Image:** [03_wildlife_ai_verification_workflow.png](03_wildlife_ai_verification_workflow.png)
- **Summary:** Shows `POST /api/wildlife/detect` -> isolated YOLOv8n inference (`conf >= 0.40`) -> `Potential AI Detection – Pending Officer Verification` (`incident_id = NULL`) -> RBAC-gated Officer Verify (creates incident + history), Officer Reject (false alarm), or Viewer (`401`/`403` denied).

## 4. Database Entity-Relationship Overview
- **Image:** [04_database_er_overview.png](04_database_er_overview.png)
- **Summary:** Maps all 13 SQLAlchemy models from `backend/app/models/entities.py` (`users`, `revoked_tokens`, `forest_sectors`, `camera_trap_stations`, `incidents`, `alerts`, `uploaded_images`, `incident_history`, `sync_logs`, `satellite_observations`, `satellite_comparisons`, `camera_trap_submissions`, `fire_hotspots`).
