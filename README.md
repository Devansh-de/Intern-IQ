# InternIQ — Company & Internship Verification Engine

InternIQ verifies whether a company or internship offer is **Likely Genuine**, **Moderate Risk**, or **High Risk** using only the **Company Name** and **Website URL**, rendering all findings directly inside the application dashboard.

## Architecture

- **Frontend (`frontend/`)**: Next.js 15 (App Router, TypeScript, Tailwind CSS)
- **Backend (`backend/`)**: Python FastAPI + SQLite history + async verification workers:
  - **Domain & Security**: RDAP registration age/registrar, TLS/SSL validity & expiry, DNS MX/SPF/DMARC checks
  - **Website Crawler**: Scans homepage & contact/about/legal pages for emails, phones, addresses, CIN/GSTIN/Udyam IDs, LinkedIn links, and internship scam red flags
  - **Physical Office**: Geocodes extracted addresses via OpenStreetMap Nominatim (or Google Places API) with an embedded in-app map
  - **LinkedIn & Corporate Registry**: Website-discovered LinkedIn + optional Search API (`SERPER_API_KEY` / `TAVILY_API_KEY`); CIN/GSTIN/Udyam format validation, local MCA sample seed dataset, and optional live KYB API (`KYB_API_KEY` / `KYB_PROVIDER_URL`)

## Running Locally

### 1. Start the Backend (FastAPI)
```powershell
cd backend
.\.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
```

### 2. Start the Frontend (Next.js)
```powershell
cd frontend
npm run dev
```

Open `http://localhost:3000` in your browser.

## Optional Live Registry & Search Keys

Copy `backend\.env.example` to `backend\.env` and add keys if desired:
- `SERPER_API_KEY` or `TAVILY_API_KEY` — Live LinkedIn company summary & headcount enrichment
- `GOOGLE_PLACES_API_KEY` — High-confidence Google Places physical office verification
- `KYB_API_KEY` & `KYB_PROVIDER_URL` — Live MCA/CIN & MSME/Udyam registry lookups (e.g., Sandbox.co.in / Surepass)
