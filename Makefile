PYTHON ?= python3
VENV   := backend/.venv

.PHONY: setup run dev backend frontend build refresh report test lint

setup:     ## Install the Python and JavaScript dependencies
	$(PYTHON) -m venv $(VENV)
	$(VENV)/bin/pip install --upgrade pip
	$(VENV)/bin/pip install -r backend/requirements-dev.txt
	cd frontend && npm ci

run: build ## Build the dashboard and serve everything on http://localhost:8000
	cd backend && .venv/bin/uvicorn app.main:app --port 8000

dev:       ## Develop: API on :8000 and the dashboard with live reload on http://localhost:5173
	$(MAKE) -j2 backend frontend

backend:   ## Run the API on http://localhost:8000 (interactive docs at /docs)
	cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000

frontend:  ## Run the dashboard dev server on http://localhost:5173 (needs the API running)
	cd frontend && npm run dev

build:     ## Build the dashboard into frontend/dist (served by the API)
	cd frontend && npm run build

refresh:   ## Fetch the latest data from every source into the local cache
	cd backend && .venv/bin/python -m app.refresh

report:    ## Print the Recovery Index in the terminal (add SHOCK=gfc_2008 etc.)
	cd backend && .venv/bin/python -m app.report $(if $(SHOCK),--shock $(SHOCK))

test:      ## Run the backend and frontend tests
	cd backend && .venv/bin/pytest
	cd frontend && npm test

lint:      ## Check code style
	cd backend && .venv/bin/ruff check . && .venv/bin/ruff format --check .
