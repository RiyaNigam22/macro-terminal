# Macro Terminal

**Global macroeconomic intelligence, regime clustering, and interactive stress-testing — built end-to-end from World Bank data to a live React dashboard.**

Macro Terminal turns decades of World Bank indicators across 214 economies into an uncluttered, executive-ready web app. Instead of digging through spreadsheets, users can inspect global growth on an interactive map, group economies by risk profile, explore historical shocks, and run live "what-if" tariff and interest-rate simulations in plain English.
**Live Demo:** [macro-terminal-zeta.vercel.app](https://macro-terminal-zeta.vercel.app)  
**API Docs:** [macro-terminal-ukvw.onrender.com/docs](https://macro-terminal-ukvw.onrender.com/docs)

> *Note: The backend runs on Render's Free Tier and spins down after 15 minutes of inactivity. Please allow ~60 seconds for the first data load if it is waking up.*
---

## What It Solves

* **For analysts & decision-makers:** Replaces fragmented CSVs with one fast, searchable workspace tracking GDP growth, inflation, volatility, and 5-year CAGR.
* **For non-technical readers:** Pairs every chart with plain-English takeaways, hover tooltips, and a live scenario summary—no finance or statistics background required.
* **For engineering teams:** Demonstrates a production-style analytics pipeline with automated ETL, dbt Silver/Gold modeling, DuckDB warehousing, pipeline health monitoring, and 65 passing backend tests.

---

## Three-Page Workspace

1. **Macro Overview**
   * **Interactive World Growth Map:** Built with `react-simple-maps` and `world-atlas` (offline-ready, zero API keys). Zoom, pan, toggle between **10Y Avg Growth**, **5Y CAGR**, and **Volatility (σ)**, and click any country to add it to the comparison chart.
   * **Multi-Country Time-Series Explorer:** Compare economies side-by-side with Linear/Log scaling and historical shock context.
2. **Risk & Regimes**
   * **Risk–Return Scatter:** Plots historical growth against volatility across 179 economies with complete clustering series.
   * **K-Means Regime Cards:** Automatically groups economies into macro regimes with average growth, volatility (σ), and inflation benchmarks.
3. **Stress Test & Shocks**
   * **Monte Carlo What-If Simulator:** Adjust forecast horizon (1–30 years), tariff shock (-10% to +10%), and interest-rate adjustment (-5% to +5%). Displays percentile outcome bands alongside a white dashed **Baseline (0% shock)** curve and an auto-updating plain-English impact summary.
   * **Economic Shock Explorer:** Clickable wave bar chart and searchable table surfacing statistical GDP outliers (e.g., 2009 Financial Crisis, 2020 COVID-19 shock) with country-specific context.

> **Note on the simulator:** The Monte Carlo engine is an illustrative sensitivity and stress-testing model based on historical trends and volatility—not a point forecast.

---

## Architecture & Tech Stack

```
World Bank API → Python ETL → DuckDB Warehouse → dbt (Silver / Gold) → FastAPI → React + Vite
                                    │
                            Monitoring & Alerts (SQLite + JSONL)
```

| Layer | Technologies |
| :--- | :--- |
| **Data & Transformation** | Python, DuckDB, dbt (`stg_world_bank_indicators`, `fct_gdp_anomalies`, `fct_gdp_cagr_volatility`), Polars |
| **Backend API & ML** | FastAPI, Pydantic, scikit-learn (K-Means clustering), NumPy (Monte Carlo simulation) |
| **Frontend UI** | React, Vite, Tailwind CSS, Recharts, `react-simple-maps`, `d3-scale`, `world-atlas`, `lucide-react` |
| **Ops & Quality** | pytest (65 passing backend tests), GitHub Actions scheduled ETL, custom pipeline monitoring & alert store |
| **Deployment** | Render (FastAPI backend) + Vercel (React/Vite frontend) |

---

## Repository Structure

```text
macro-terminal/
├── backend/              # FastAPI app, routers, schemas, clustering & Monte Carlo services, tests
├── dbt_project/          # Silver & Gold SQL models, generic tests, data quality assertions
├── etl/                  # World Bank API extractor and unit tests
├── frontend/             # React + Vite dashboard (3 pages, world map, simulator, monitoring drawer)
├── monitoring/           # Pipeline freshness, database & dbt collectors, alert store
├── scripts/              # Pipeline runner, blue/green DB publishing, scheduled refresh helpers
├── data/                 # Active database pointer, pipeline status, and monitoring logs
└── .github/workflows/    # Scheduled ETL automation
```

---

## Run Locally

### 1. Backend (FastAPI + DuckDB)
```bash
python -m venv .venv
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
uvicorn backend.main:app --reload --port 8000
```
API docs are available at `http://localhost:8000/docs`.

### 2. Frontend (React + Vite)
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173` in your browser.

### 3. Verify Tests & Build
```bash
# Backend test suite
python -m pytest -q

# Frontend production build
cd frontend && npm run build
```

---

## Deployment

* **Backend (Render):** Build with `pip install -r requirements.txt` and start with `uvicorn backend.main:create_app --factory --host 0.0.0.0 --port $PORT`. Add your Vercel frontend domain to `CORSMiddleware` `allow_origins` in `backend/main.py`.
--port $PORT`. Add your Vercel frontend domain to `CORSMiddleware` `allow_origins` in `backend/main.py`.
* **Frontend (Vercel):** Set Root Directory to `frontend`, Build Command to `npm run build`, Output Directory to `dist`, and environment variable `VITE_API_BASE_URL` to your Render API endpoint (`/api/v1`).

---

## Author

Built by **Riya Nigam** — [GitHub](https://github.com/RiyaNigam22)