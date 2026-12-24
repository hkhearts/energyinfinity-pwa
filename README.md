# SolarIQ — AI-Powered Solar Estimation Progressive Web App

**SolarIQ** is a minimal, mobile-first Progressive Web App (PWA) focused on a single workflow:

**Open PWA → Scan/Upload Electricity Bill → OCR → Extract Data → Analyse → Generate Solar BOQ & Savings Report.**

---

## Key Capabilities

1. **Mobile-First Bill Capture & Upload**:
   - Live camera scanning via `navigator.mediaDevices.getUserMedia()` with native `<input capture="environment">` fallback for iOS Safari and restricted browsers.
   - File upload support for `JPG`, `JPEG`, `PNG`, `WEBP`, and `PDF` (up to 10 MB) with pre-analysis preview.
   - Installable PWA with Web App Manifest, Service Worker, standalone display mode, and offline shell (`offline.html`).

2. **Interchangeable OCR & Structured Extraction**:
   - Server-side PDF native text extraction + image preprocessing + EasyOCR (`LocalPdfAndEasyOcrProvider`).
   - Optional server-side Google Cloud Vision API (`GoogleCloudVisionProvider` via `GOOGLE_CLOUD_VISION_API_KEY`).
   - Optional browser-side Tesseract.js fallback (`tesseract.js`).
   - Extracts 16 bill fields (including Tamil Nadu TANGEDCO bi-monthly bills) with per-field confidence indicators and editable confirmation screen (**Electricity Bill Details**).

3. **Solar Comparison, BOQ, Savings & ROI Engines**:
   - Consumption normalization (30-day monthly and 60-day bi-monthly TANGEDCO billing cycles).
   - 1 kW to 5 kW comparison: monthly/annual generation, usage coverage, installation cost, monthly/annual savings, rooftop area (`8–10 m²/kW`), simple payback, and 25-year ROI.
   - Slab-based tariff modeling (TANGEDCO Domestic LT-IA, Commercial LT-V, Industrial LT-IIIB, and clearly labelled illustrative fallback tariffs) separating self-consumption, export credits, and fixed charges.
   - 12-component configurable BOQ (`on_grid` default with no battery costs, plus `off_grid` and `hybrid`) distinguishing DC kWp vs AC kW, optional items, and composite GST.
   - Separate eligibility-verified PM Surya Ghar subsidy calculation (never auto-deducted without eligibility verification).
   - Vector PDF proposal download (`POST /api/report/generate`).

4. **CAD-to-3D Rooftop Intelligence & Facade Solar Placement**:
   - Supports `DXF` (native `ezdxf` parsing with `$INSUNITS` mm/cm/m/ft/in), `DWG` (via optional external `dwg2dxf` / `ODAFileConverter` / `CAD_CONVERTER_CMD`), `SVG`, multi-page `PDF` (vector + scanned OCR/CV), and `PNG/JPG/JPEG/WEBP` plans/photos.
   - Interactive 2D Drawing Review & 2-Point Scale Calibration (`DrawingReview.tsx`) with zoom/pan/rotate, layer/geometry confidence legend, wall corrections, floor/roof/height confirmation.
   - Lazy-loaded interactive Three.js / React Three Fiber 3D building scene (`Building3DScene.tsx` + `Solar3DPlanner.tsx`) with WebGL 2D CAD fallback (`Rooftop2DFallback.tsx`), rooftop cutaway/hide-roof, 2-point distance measurement, and live parametric module placement (`550Wp TOPCon`, `380Wp CIGS`, `540Wp Mono PERC`, `580Wp HJT`).
   - Independent exterior facade solar feasibility excluding doors/windows/balconies, reconciled with bill demand and combined PDF export (`POST /api/report/combined`).

---

## Project Structure

```text
solariq-pwa/
├── frontend/                  # React + TypeScript + Vite + Tailwind + vite-plugin-pwa
│   ├── public/
│   │   ├── favicon.svg
│   │   ├── manifest.json
│   │   ├── offline.html
│   │   └── icons/
│   └── src/
│       ├── components/
│       ├── pages/
│       ├── services/
│       ├── hooks/
│       └── utils/
└── backend/                   # Python + FastAPI + Pydantic + PyMuPDF + EasyOCR
    ├── app/
    │   ├── config/            # solar_config.py, tariff_config.py, pricing_config.py, settings.py
    │   ├── routes/            # bill.py, ocr.py, solar.py, report.py
    │   ├── schemas/           # bill.py, solar.py
    │   └── services/          # file_security.py, ocr_engine.py, bill_parser.py, consumption_engine.py, solar_engine.py, boq_engine.py, roi_engine.py, report_generator.py
    └── tests/
```

---

## Local Development

### 1. Backend (FastAPI)

```bash
cd solariq-pwa/backend
cp .env.example .env
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Health check: `http://127.0.0.1:8000/api/health`

### 2. Frontend (React + Vite PWA)

```bash
cd solariq-pwa/frontend
cp .env.example .env
npm install
npm run dev
```

Open `http://localhost:5173` in your browser. Vite proxies `/api/*` requests to `http://127.0.0.1:8000`.

---

## Running Tests

### Backend

```bash
cd solariq-pwa/backend
python -m pytest -p no:langsmith -v
```

### Frontend

```bash
cd solariq-pwa/frontend
npm test
npm run build
```

---

## Production Deployment

1. **Backend (HTTPS)**:
   - Deploy `solariq-pwa/backend` to Render, Railway, Fly.io, or Cloud Run with HTTPS enabled.
   - Set `ALLOWED_ORIGINS` to your production frontend origin (e.g. `https://solariq.example.com`).
   - Optionally set `OCR_PROVIDER=google_vision` and `GOOGLE_CLOUD_VISION_API_KEY=...` on the server only (never in frontend env vars).
2. **Frontend (Vercel)**:
   - Deploy `solariq-pwa/frontend` to Vercel.
   - Set `VITE_API_BASE_URL` to your HTTPS FastAPI backend URL.
   - Verify HTTPS is active (required for `navigator.mediaDevices.getUserMedia()` and Service Worker registration).
