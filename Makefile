PYTHON ?= python3
VENV   := backend/.venv

.PHONY: setup backend refresh report test lint

setup:     ## Create the Python environment and install dependencies
	$(PYTHON) -m venv $(VENV)
	$(VENV)/bin/pip install --upgrade pip
	$(VENV)/bin/pip install -r backend/requirements-dev.txt

backend:   ## Run the API on http://localhost:8000 (interactive docs at /docs)
	cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000

refresh:   ## Fetch the latest data from every source into the local cache
	cd backend && .venv/bin/python -m app.refresh

report:    ## Print the Recovery Index in the terminal (add SHOCK=gfc_2008 etc.)
	cd backend && .venv/bin/python -m app.report $(if $(SHOCK),--shock $(SHOCK))

test:      ## Run the test suite
	cd backend && .venv/bin/pytest

lint:      ## Check code style
	cd backend && .venv/bin/ruff check . && .venv/bin/ruff format --check .
