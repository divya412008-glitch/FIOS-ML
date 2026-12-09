# ForestVigil AI – Step-by-Step Live Demonstration Guide

**Estimated Demo Time:** 8–10 minutes  
**Default Officer Login:** `officer@forestvigil.in` / `Forest@123` (Admin / DFO)  
**Optional Read-Only Viewer Login:** `temp.viewer@forestvigil.in` / `Password123!`

---

## Step 1: Start Backend & Frontend Locally

Open two terminals from the project root (`C:\Users\divya\OneDrive\Desktop\FIOS`):

**Terminal 1 – FastAPI Backend (`http://127.0.0.1:8000`):**
```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

**Terminal 2 – React Vite Frontend (`http://127.0.0.1:5173`):**
```powershell
cd frontend
npm run dev -- --host 127.0.0.1 --port 5173
```

Verify both respond:
- Backend Swagger/Health: http://127.0.0.1:8000/api/health
- Frontend App: http://127.0.0.1:5173

---

## Step 2: Login
1. Open http://127.0.0.1:5173/login in Chrome.
2. Sign in using `officer@forestvigil.in` / `Forest@123`.
3. Point out JWT authentication and role-based access (`admin`, `senior_ranger`, `officer`, `viewer`).

---

## Step 3: Unified Dashboard Overview (`/dashboard`)
1. Show the **6 KPI cards** (Real Operational Incidents, Pending Review, Verified, Responding, Resolved, Critical/High Priority).
2. Point out the **Include Demo Data** toggle (unchecked by default so demo samples never inflate real counts).
3. Show the **5 Module Summary Cards** (Forest Fire, Deforestation, Landslide, Wildlife, Animal Injury) and the **NASA FIRMS Sync Status** (showing `0` honestly when no hotspots exist or API key is unconfigured).
4. Demonstrate filtering by Forest Sector, Status, or Severity.

---

## Step 4: Forest Fire Monitoring (`/monitoring` & `/fire-detection`)
1. Open **Satellite & Sector Monitoring** (`/monitoring`) to show NASA FIRMS VIIRS status and the Sentinel-2 L2A STAC imagery explorer.
2. Emphasize the scientific notice: *optical satellite imagery is periodic (~5-day revisit), not continuous video*.
3. Optionally open `/fire-detection` to show the OpenCV Phase-1 thermal/smoke pre-screening notice (`is_trained_dl_model: false`).

---

## Step 5: Deforestation & Landslide Screening (`/deforestation` & `/landslide`)
1. Open `/deforestation` to show sector selection, Sentinel-2 scene candidate dates, cloud-cover filtering, and officer review statuses (`Pending`, `Verified Potential Deforestation`, `Escalated`, `False Positive`).
2. Open `/landslide` to show Sentinel-2 + Copernicus DEM slope + Open-Meteo rainfall screening.
3. Explain that both use deterministic geospatial/CV screening until dedicated DL weights are trained.

---

## Step 6: Wildlife AI Upload & Multi-Detection Overlay (`/wildlife`)
1. Open **Wildlife Monitoring** (`/wildlife`) and point out the banner:
   - Shows `YOLOv8 Wildlife Prototype Active (INFERENCE_COMPLETED)` (`best.pt`, threshold `0.40`).
   - Lists supported 5 classes (`deer`, `wild_boar`, `asian_elephant`, `leopard`, `tiger`) and notes `Gaur` and `Sloth Bear` are unsupported.
2. Upload a multi-detection held-out test image:
   `research/datasets/expanded_600/images/test/wcs_wild_boar_animals_0327_1645.jpg`
3. Click **Upload & Run AI Detection**:
   - First call warms up the isolated Python 3.11 worker (~5.9s); subsequent calls run in ~0.26s.
   - Show the **4** `Wild Boar` detections, confidence percentages, and scaled bounding boxes.
   - Toggle **Interactive Boxes (4)** vs **Server Annotated**.
4. Upload an empty frame (`research/datasets/expanded_600/images/test/wcs_empty_animals_0326_0073.jpg`) to demonstrate **No Animals Detected Above Threshold** (`0` false positives).

---

## Step 7: Officer Verification Workflow
1. Point out the tag: **`Potential AI Detection – Pending Officer Verification`** (`incident_id = null` until verified).
2. Explain that animal detection **never** automatically implies injury or poaching.
3. Click **Verify Detection** on a sighting (or **Reject Detection** on the empty frame) and switch to **Review Queue** to show status synchronization.

---

## Step 8: Animal Injury Manual Reporting (`/animal-injury` & `/wildlife` Tab 2)
1. Open **Animal Injury Triage** (`/animal-injury`) or Tab 2 (**Injury & Hunting Reports**) in `/wildlife`.
2. Explain why injury triage relies on **manual field reports and veterinary photo review** rather than satellite or ordinary species detection.
3. Click an existing triage case (e.g., `FLD-261207-D1B9`) to open `IncidentDetailModal`, showing `Latest Saved Verification Note`, `Assigned Response Unit` (`Nilambur Rapid squad B`), and immutable audit history.

---

## Step 9: Alerts, Map, and Incident Management (`/alerts`, `/map`)
1. Open `/alerts` to show pending/verified/responding filters and quick-triage actions.
2. Open `/map` to show georeferenced incidents, forest sectors, camera traps, and FIRMS hotspots on Leaflet (OpenStreetMap / Satellite tile toggle).

---

## Step 10: Honest Limitations Summary (Closing Talking Points)
- Wildlife YOLOv8n is a **5-class research prototype** (`0.8166` mAP50 on 90 held-out test images); Leopard (`20` images) and low-light Deer recall (`0.4583`) need larger datasets.
- Fire, Deforestation, Landslide, and Injury modules use **geospatial/CV screening and manual reporting**, not trained deep-learning classifiers.
- Zero counts and `MODEL_NOT_CONFIGURED` states are always preserved honestly.
