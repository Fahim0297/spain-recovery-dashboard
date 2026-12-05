"""FastAPI application: serves the Recovery Index and its indicators to the dashboard.

Interactive documentation for every endpoint is at http://localhost:8000/docs.

Environment variables (all optional):
    RECOVERY_DB         path of the SQLite cache (default backend/data/cache/store.sqlite)
    REFRESH_HOURS       how often to fetch new data in the background (default 6)
    DISABLE_SCHEDULER   set to 1 to switch off background refreshes (used by the tests)
"""

from __future__ import annotations

import logging
import os
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app import schemas
from app.service import DashboardService, InvalidShock

log = logging.getLogger(__name__)

# The built React dashboard (make build). When present, it is served at http://localhost:8000/
FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"

ShockParam = Query(None, description="Preset shock key, e.g. covid_2020 (default) or gfc_2008")
CustomParam = Query(None, description="Any month as the shock, e.g. 2025-04 (overrides shock)")


def _scheduler(service: DashboardService, hours: float, stop: threading.Event) -> None:
    """Refresh shortly after startup, then every `hours`."""
    stop.wait(5)  # let the server start answering first
    while not stop.is_set():
        try:
            outcomes = service.refresh()
            failed = [o.series_id for o in outcomes if not o.ok]
            log.info("Background refresh done; failed sources: %s", failed or "none")
        except Exception:  # never let the scheduler thread die
            log.exception("Background refresh crashed")
        stop.wait(hours * 3600)


def create_app(service: DashboardService | None = None, scheduler: bool | None = None) -> FastAPI:
    service = service or DashboardService.default()
    run_scheduler = scheduler if scheduler is not None else os.getenv("DISABLE_SCHEDULER") != "1"
    hours = float(os.getenv("REFRESH_HOURS", "6"))

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        stop = threading.Event()
        if run_scheduler:
            threading.Thread(target=_scheduler, args=(service, hours, stop), daemon=True).start()
        yield
        stop.set()

    registry = service.registry
    app = FastAPI(
        title=f"{registry.country.name} Economy Recovery Monitor API",
        description="Live indicators and a Recovery Index for monitoring recovery after a shock.",
        version="0.1.0",
        lifespan=lifespan,
    )
    # The React dev server runs on another port, so the browser needs permission to call the API.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )

    def window(shock: str | None, custom: str | None):
        try:
            return service.window(shock, custom)
        except KeyError as exc:
            raise HTTPException(404, f"unknown shock '{shock}'") from exc
        except InvalidShock as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.get("/api/health", tags=["meta"])
    def health() -> dict:
        return {"status": "ok"}

    @app.get("/api/registry", tags=["meta"])
    def get_registry() -> dict:
        """What the dashboard tracks and why."""
        fields = {
            "id",
            "name",
            "role",
            "group",
            "frequency",
            "unit",
            "higher_is_better",
            "compare_as",
            "typical_lag_days",
            "why",
            "source_url",
        }
        return {
            "country": registry.country.model_dump(),
            "groups": {k: g.model_dump() for k, g in registry.groups.items()},
            "indicators": [i.model_dump(include=fields) for i in registry.indicators],
        }

    @app.get("/api/shocks", response_model=list[schemas.ShockPresetOut], tags=["meta"])
    def shocks():
        return [
            schemas.ShockPresetOut(
                key=k, label=s.label, shock=s.shock, baseline=s.baseline, default=s.default
            )
            for k, s in registry.shocks_newest_first()
        ]

    @app.get("/api/custom-range", response_model=schemas.CustomRangeOut, tags=["meta"])
    def custom_range():
        """The months a custom shock can start in: from 2003 (enough history for a baseline
        and calm years) to the latest month with index data."""
        return service.custom_range()

    @app.get("/api/recovery", response_model=schemas.RecoveryOut, tags=["recovery"])
    def recovery(shock: str | None = ShockParam, custom: str | None = CustomParam):
        """The Recovery Index, its four categories, the Sentiment signal, the GDP check and a
        summary of every scored indicator."""
        return service.recovery(window(shock, custom))

    @app.get(
        "/api/indicators/{indicator_id}", response_model=schemas.IndicatorDetail, tags=["recovery"]
    )
    def indicator(
        indicator_id: str, shock: str | None = ShockParam, custom: str | None = CustomParam
    ):
        """Full history of one indicator: value, score and change against the baseline."""
        w = window(shock, custom)
        try:
            return service.indicator_detail(indicator_id, w)
        except KeyError as exc:
            raise HTTPException(404, f"unknown indicator '{indicator_id}'") from exc

    @app.get("/api/compare", response_model=schemas.CompareOut, tags=["robustness"])
    def compare(custom: str | None = CustomParam):
        """Every preset shock lined up by months since the shock, with readings after one,
        two and five years. Pass custom= to add a chosen month."""
        return service.compare(window(None, custom) if custom else None)

    @app.get("/api/sensitivity", response_model=schemas.SensitivityOut, tags=["robustness"])
    def sensitivity(shock: str | None = ShockParam, custom: str | None = CustomParam):
        """Weight test: the index recomputed under every weighting in the configured grid,
        the index with each category left out, and the weights that would track GDP best."""
        return service.sensitivity(window(shock, custom))

    @app.get("/api/context", response_model=list[schemas.ContextItem], tags=["context"])
    def context(shock: str | None = ShockParam, custom: str | None = CustomParam):
        """Risk panel (inflation, bond spread) and tourism detail: watched, not scored."""
        return service.context(window(shock, custom))

    @app.get("/api/pulse", response_model=schemas.PulseOut, tags=["context"])
    def pulse():
        """Near-real-time electricity pulse: last 28 days against a year earlier."""
        return service.pulse()

    @app.get("/api/status", response_model=schemas.StatusOut, tags=["meta"])
    def status():
        """Data freshness for every source."""
        return service.status()

    @app.post("/api/refresh", response_model=schemas.RefreshOut, tags=["meta"])
    def refresh():
        """Fetch the latest data now, in the background."""
        started = service.refresh_in_background()
        message = "refresh started" if started else "a refresh is already running"
        return schemas.RefreshOut(started=started, message=message)

    if FRONTEND_DIST.is_dir():  # one command serves the API and the dashboard
        app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="dashboard")
    return app


app = create_app()
