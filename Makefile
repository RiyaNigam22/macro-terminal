PYTHON ?= python
DBT ?= dbt
NPM ?= npm
.PHONY: setup etl dbt run-backend run-frontend test dev build-frontend
setup:
	$(PYTHON) -m pip install -r requirements.txt
	cd frontend && $(NPM) ci
etl:
	$(PYTHON) etl/extract_world_bank.py
dbt:
	cd dbt_project && $(DBT) run --profiles-dir . && $(DBT) test --profiles-dir .
run-backend:
	$(PYTHON) -m uvicorn backend.main:app --reload --port 8000
run-frontend:
	cd frontend && $(NPM) run dev
test:
	$(PYTHON) -m pytest -q
	cd dbt_project && $(DBT) test --profiles-dir .
dev:
	$(MAKE) -j2 run-backend run-frontend
build-frontend:
	cd frontend && $(NPM) run build
