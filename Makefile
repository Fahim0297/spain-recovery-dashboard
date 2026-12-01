PYTHON ?= python3
VENV   := backend/.venv

.PHONY: setup backend test lint

setup:     ## Create the Python environment and install dependencies
	$(PYTHON) -m venv $(VENV)
	$(VENV)/bin/pip install --upgrade pip
	$(VENV)/bin/pip install -r backend/requirements-dev.txt

backend:   ## Run the API on http://localhost:8000 (interactive docs at /docs)
	cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000

test:      ## Run the test suite
	cd backend && .venv/bin/pytest

lint:      ## Check code style
	cd backend && .venv/bin/ruff check . && .venv/bin/ruff format --check .
