"""Load the cached series and prepare them for the Recovery Index.

Most indicators are used exactly as published. Electricity is the exception: its monthly
totals are converted to "demand at normal weather and working days" (see weather.py).
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from app.config import Registry
from app.recovery import turbulent_periods
from app.store import Store
from app.weather import WeatherModel, fit, normalise


@dataclass
class Inputs:
    series: dict[str, pd.Series]
    weather_model: WeatherModel | None
    weather_note: str


def load_inputs(registry: Registry, store: Store) -> Inputs:
    series: dict[str, pd.Series] = {}
    model, note = None, ""
    for ind in registry.indicators:
        if ind.seasonal != "weather_adjusted":
            data = store.load(ind.id)
            if not data.empty:
                series[ind.id] = data
            continue
        raw = store.load(f"{ind.id}_raw")
        if raw.empty:
            continue
        weather = pd.DataFrame(
            {"hdd": store.load("weather_hdd"), "cdd": store.load("weather_cdd")}
        ).dropna()
        try:
            model = fit(raw, weather, list(turbulent_periods(registry)))
            series[ind.id] = normalise(raw, weather, model)
            note = (
                f"Adjusted for weather and working days (explains {model.r2:.0%} of "
                f"year-on-year swings, estimated on {model.n_months} calm months)"
            )
        except ValueError as exc:  # not enough overlapping weather history
            series[ind.id] = raw
            note = f"Not weather-adjusted: {exc}"
    return Inputs(series=series, weather_model=model, weather_note=note)
