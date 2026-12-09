# ForestVigil AI — Backend API

FastAPI + SQLAlchemy + PostgreSQL/Alembic + OpenCV + Modular PyTorch/YOLO Backend.

## Folder Architecture

```text
backend/
├── alembic/                 # Database migration scripts
├── app/
│   ├── core/                # Config, JWT security, seed data
│   ├── database/            # SQLAlchemy engine, session, PostgreSQL/SQLite fallback check
│   ├── ml/                  # Modular ML detectors (fire, deforestation, landslide, wildlife, hunting)
│   ├── models/              # ORM tables (users, incidents, alerts, uploaded_images, incident_history)
│   ├── routers/             # API endpoints (/auth, /dashboard, /incidents, /uploads, /detection, /satellite, /alerts, /map, /reports)
│   ├── schemas/             # Pydantic validation schemas
│   ├── services/            # Satellite, FIRMS, Earth Engine, email, alert, OpenCV analysis services
│   ├── utils/               # File upload validation & geo utilities
│   └── main.py              # FastAPI app & Swagger/ReDoc configuration
├── ml_models/               # Place trained .pt / .pth model weights here in Phases 3–4
├── tests/                   # Pytest integration suite
├── uploads/                 # Validated uploaded imagery
├── .env.example             # Environment variable template
├── docker-compose.yml       # Optional PostgreSQL 16 service
└── requirements.txt
```

## Setup & Startup Commands

1. **Create & activate virtual environment** (already prepared at `backend/.venv`):
   ```powershell
   cd c:\Users\divya\OneDrive\Desktop\FIOS\backend
   .\.venv\Scripts\pip.exe install -r requirements.txt
   ```

2. **Configure environment variables**:
   Copy `.env.example` to `.env` and set `SECRET_KEY`, `DATABASE_URL` (PostgreSQL), and optional `NASA_FIRMS_MAP_KEY` / Google Earth Engine / SMTP keys.

3. **Run Alembic database migrations** (creates/updates tables in PostgreSQL or SQLite):
   ```powershell
   .\.venv\Scripts\alembic.exe upgrade head
   ```

4. **Start FastAPI server**:
   ```powershell
   .\.venv\Scripts\uvicorn.exe app.main:app --reload --host 127.0.0.1 --port 8000
   ```
   - Swagger UI: `http://127.0.0.1:8000/docs`
   - ReDoc UI: `http://127.0.0.1:8000/redoc`

5. **Run automated tests**:
   ```powershell
   cd c:\Users\divya\OneDrive\Desktop\FIOS
   backend\.venv\Scripts\pytest.exe backend\tests\test_api.py -v
   ```
