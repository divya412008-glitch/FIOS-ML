# ForestVigil AI — Intelligent Forest Surveillance and Emergency Detection System

**NIELIT Calicut Machine Learning Internship Project (Phase 1 Operational Platform)**

ForestVigil AI is a multi-source forest monitoring and emergency response web application built with **React, Vite, Tailwind CSS, Leaflet, Recharts, FastAPI, PostgreSQL/SQLite, and OpenCV**.

## Features Implemented (14 Modules)
1. **Officer Login & Registration** (`bcrypt` + JWT authentication)
2. **Main Dashboard** (KPI cards, incident trends, category breakdown, recent incidents)
3. **Forest Monitoring** (Sentinel-2/Landsat pass schedule, cloud-cover telemetry, NASA FIRMS hotspot feed)
4. **Forest Fire Detection** (OpenCV spectral flame & smoke pre-screening + annotated output)
5. **Deforestation Detection** (Bi-temporal Excess Greenness change analysis on Before/After uploads)
6. **Landslide Detection** (Exposed soil & slope-edge scar screening)
7. **Wildlife Monitoring** (Camera-trap telemetry + foreground subject/quality screening)
8. **Animal Injury Triage** (Camera-trap & field-staff veterinary triage workflow)
9. **Hunting & Poaching Alerts** (Camera-trap + acoustic/perimeter patrol breach reporting)
10. **Interactive Forest Map** (Leaflet + OpenStreetMap / Esri Satellite toggle, sector & trap layers)
11. **Emergency Alert Management** (Verify, Dispatch/Responding, Resolve, Reject with audit logs)
12. **Incident History** (Searchable archive + CSV export)
13. **Reports & Analytics** (Sector analytics, verification rate, ML evaluation matrix)
14. **User Profile & Settings** (Profile editor, password update, confidence thresholds, model registry)

## Demo Officer Credentials
- **Email:** `officer@forestvigil.in`
- **Password:** `Forest@123`

## Running Locally

### 1. Backend (FastAPI)
```powershell
cd c:\Users\divya\OneDrive\Desktop\FIOS\backend
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```
- Optional PostgreSQL: run `docker compose up -d` inside `backend/` and configure `DATABASE_URL` in `backend/.env`. When PostgreSQL is unavailable, the backend automatically uses local `forestvigil.db`.

### 2. Frontend (React + Vite)
```powershell
cd c:\Users\divya\OneDrive\Desktop\FIOS\frontend
npm run dev
```
Open `http://localhost:5173`.
