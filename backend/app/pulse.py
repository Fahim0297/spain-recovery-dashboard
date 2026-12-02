"""The electricity pulse: the most up-to-date reading on the dashboard (about 5 days old).

For each day: total demand over the last 28 days against the same 28 days a year earlier
(364 days back, so both windows have the same mix of weekdays and weekends), with the
difference in weather between the two windows removed using the monthly weather model.

It shows direction, not level: positive means demand is running above last year.
"""

from __future__ import annotations

import pandas as pd

from app.weather import WeatherModel

WINDOW_DAYS = 28
YEAR_AGO_DAYS = 364  # 52 weeks: keeps weekdays aligned


def electricity_pulse(
    demand: pd.Series,
    temperature: pd.Series,
    model: WeatherModel | None,
    heating_base: float,
    cooling_base: float,
    window: int = WINDOW_DAYS,
) -> pd.DataFrame:
    """Daily series of the 28-day year-on-year change in demand, raw and weather-adjusted (%)."""
    demand = demand.asfreq("D")
    rolling = demand.rolling(window, min_periods=window).sum()
    raw = 100 * (rolling / rolling.shift(YEAR_AGO_DAYS) - 1)

    result = pd.DataFrame({"raw": raw})
    if model is not None and not temperature.empty:
        temp = temperature.asfreq("D").reindex(demand.index)
        hdd = (heating_base - temp).clip(lower=0).rolling(window, min_periods=window).sum()
        cdd = (temp - cooling_base).clip(lower=0).rolling(window, min_periods=window).sum()
        effect = model.b_hdd * (hdd - hdd.shift(YEAR_AGO_DAYS)) + model.b_cdd * (
            cdd - cdd.shift(YEAR_AGO_DAYS)
        )
        result["adjusted"] = 100 * ((1 + raw / 100) / (1 + effect / 100) - 1)
    else:
        result["adjusted"] = float("nan")
    return result.dropna(subset=["raw"])
