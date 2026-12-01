"""FastAPI application: serves indicator data and the Recovery Index to the frontend."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import load_registry

registry = load_registry()

app = FastAPI(
    title=f"{registry.country.name} Economic Recovery API",
    description="Live indicators and a Recovery Index for monitoring recovery after a shock.",
    version="0.1.0",
)

# The React dev server runs on a different port, so the browser needs permission to call the API.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["GET"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/api/registry")
def get_registry() -> dict:
    """What the dashboard tracks and why (no data yet; that arrives in Step 4)."""
    return {
        "country": registry.country.model_dump(),
        "groups": {k: g.model_dump() for k, g in registry.groups.items()},
        "shocks": {k: s.model_dump() for k, s in registry.shocks.items()},
        "indicators": [
            i.model_dump(
                include={
                    "id",
                    "name",
                    "role",
                    "group",
                    "frequency",
                    "unit",
                    "higher_is_better",
                    "typical_lag_days",
                    "why",
                    "source_url",
                }
            )
            for i in registry.indicators
        ],
    }
