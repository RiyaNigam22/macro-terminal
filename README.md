# Macroeconomic Analytics Terminal

World Bank API → Polars/DuckDB bronze → dbt silver/gold → FastAPI analytics → React/Vite terminal.

## Requirements
Python 3.11+, Node.js 20+, npm, Make, and internet access for initial World Bank extraction. Use a virtual environment (recommended).

## Setup and first run

```bash
cd macro-terminal
python -m venv .venv
source .venv/bin/activate  # Windows PowerShell: .venv\Scripts\Activate.ps1
make setup
make etl              # creates data/macroeconomic_data.duckdb
make dbt              # builds silver/gold and runs dbt tests
make test             # pytest and dbt tests
```

Start two terminals from the repository root with the same Python virtual environment activated:

```bash
make run-backend       # http://localhost:8000/docs
```

```bash
make run-frontend      # http://localhost:5173
```

Alternatively `make dev` runs both using parallel Make processes. `make build-frontend` checks production bundling.

## Configuration

- DuckDB: `data/macroeconomic_data.duckdb` relative to repository root. ETL and backend use absolute paths derived from their source location; dbt uses `../data/macroeconomic_data.duckdb` relative to `dbt_project/`.
- `MACRO_DB_PATH`: override backend database location.
- `DUCKDB_PATH`: override dbt database location (relative to `dbt_project/` if not absolute).
- `MACRO_CORS_ORIGINS`: comma-separated allowed origins, defaults include `http://localhost:5173`.
- `VITE_API_BASE_URL`: optional frontend API URL, defaults to `http://localhost:8000/api/v1`.

## Architecture and operations

- `etl/`: paginated World Bank extraction with retries, idempotent bronze upserts and ingestion audit log.
- `dbt_project/`: sources, silver normalization, gold GDP volatility/CAGR and anomaly marts, schema/data tests.
- `backend/`: repository SQL, FastAPI routes, Monte Carlo simulation, clustering, macro-event annotations, validation and tests.
- `frontend/`: Vite + React + Tailwind v4 terminal, chart views, simulation controls and pipeline inspection.
- `.github/workflows/scheduled_etl.yml`: scheduled weekly extract, dbt run/test, pytest and dbt artifact upload. CI runner data is ephemeral; persist/publish DuckDB snapshots externally if durable scheduled refreshes are required.

### Important production considerations

DuckDB is a local single-writer database. Do not run ETL/dbt writes while a long-running backend holds a conflicting read-only connection to the same file. Use a maintenance window or publish an atomic validated snapshot and restart readers. The current setup is appropriate for local and single-host deployments; production deployment also needs durable snapshot storage, monitoring, secrets management, authentication where required, and a deployment workflow for frontend/backend. The GitHub Actions workflow validates ETL; it does not deploy services.
