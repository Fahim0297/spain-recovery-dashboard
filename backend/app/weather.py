"""Weather and working-day adjustment for electricity demand.

Monthly demand swings with the weather (heating in cold months, air conditioning in hot
ones) and with the number of working days. Those swings are not economic activity, so
we estimate their effect and express demand "at normal weather":

    effect (% of demand) = b_hdd * (HDD - normal HDD) + b_cdd * (CDD - normal CDD)
                         + b_wd  * (working days - normal working days)
    adjusted demand      = demand / (1 + effect / 100)

The coefficients are estimated from year-on-year changes (so the seasonal pattern cancels
out), using only months outside shock periods. Red Electrica applies the same kind of
correction (for temperature and working days) in its own reports.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class WeatherModel:
    b_hdd: float  # % change in demand per extra heating degree-day in the month
    b_cdd: float  # % change in demand per extra cooling degree-day in the month
    b_wd: float  # % change in demand per extra working day in the month
    r2: float  # share of year-on-year demand swings explained
    n_months: int  # months used to estimate the model


def monthly_degree_days(
    daily_temp: pd.Series, heating_base: float, cooling_base: float
) -> pd.DataFrame:
    """Heating and cooling degree-days per month, from a daily mean temperature series.
    Only complete months are returned."""
    temp = daily_temp.sort_index()
    frame = pd.DataFrame(
        {
            "hdd": (heating_base - temp).clip(lower=0),
            "cdd": (temp - cooling_base).clip(lower=0),
            "days": 1,
        },
        index=pd.DatetimeIndex(temp.index),
    )
    monthly = frame.groupby(frame.index.to_period("M")).sum()
    complete = monthly["days"] == monthly.index.days_in_month
    return monthly.loc[complete, ["hdd", "cdd"]]


def complete_month_totals(daily: pd.Series) -> pd.Series:
    """Sum a daily series into months, keeping only months with every day present."""
    daily = daily.sort_index()
    grouped = daily.groupby(pd.DatetimeIndex(daily.index).to_period("M"))
    totals, counts = grouped.sum(), grouped.count()
    return totals[counts == totals.index.days_in_month]


def working_days(periods: pd.PeriodIndex) -> pd.Series:
    """Monday-to-Friday days in each month (national holidays are not modelled)."""
    counts = [np.busday_count(p.start_time.date(), (p + 1).start_time.date()) for p in periods]
    return pd.Series(counts, index=periods, dtype=float)


def _features(weather: pd.DataFrame) -> pd.DataFrame:
    feats = weather[["hdd", "cdd"]].copy()
    feats["wd"] = working_days(feats.index)
    return feats


def fit(
    demand: pd.Series,
    weather: pd.DataFrame,
    exclude: tuple[tuple[pd.Period, pd.Period], ...] = (),
) -> WeatherModel:
    """Estimate the weather and working-day effects on demand.

    Uses year-on-year changes: demand growth on the same month last year, against the
    change in degree-days and working days. A month is used only if neither it nor the
    month a year earlier falls inside an excluded (shock) window.
    """
    feats = _features(weather)
    data = pd.DataFrame({"demand": demand}).join(feats, how="inner").sort_index()
    data = data.reindex(pd.period_range(data.index.min(), data.index.max(), freq="M"))
    lagged = data.shift(12)

    y = 100 * (data["demand"] / lagged["demand"] - 1)
    x = pd.DataFrame({c: data[c] - lagged[c] for c in ["hdd", "cdd", "wd"]})

    def excluded(p: pd.Period) -> bool:
        return any(start <= p <= end for start, end in exclude)

    calm = np.array([not (excluded(p) or excluded(p - 12)) for p in y.index])
    usable = y.notna() & x.notna().all(axis=1) & calm
    if usable.sum() < 24:
        raise ValueError(f"not enough calm months to fit the weather model ({usable.sum()})")

    design = np.column_stack([np.ones(usable.sum()), x[usable].values])
    coef, *_ = np.linalg.lstsq(design, y[usable].values, rcond=None)
    fitted = design @ coef
    resid = y[usable].values - fitted
    r2 = 1 - resid.var() / y[usable].values.var()
    return WeatherModel(
        b_hdd=float(coef[1]),
        b_cdd=float(coef[2]),
        b_wd=float(coef[3]),
        r2=float(r2),
        n_months=int(usable.sum()),
    )


def normalise(demand: pd.Series, weather: pd.DataFrame, model: WeatherModel) -> pd.Series:
    """Demand as it would have been with normal weather and a normal number of working
    days for that calendar month. Months without weather data are dropped."""
    feats = _features(weather)
    normal = feats.groupby(feats.index.month).mean()
    feats = feats.reindex(demand.index).dropna()
    month = feats.index.month
    effect = (
        model.b_hdd * (feats["hdd"].values - normal.loc[month, "hdd"].values)
        + model.b_cdd * (feats["cdd"].values - normal.loc[month, "cdd"].values)
        + model.b_wd * (feats["wd"].values - normal.loc[month, "wd"].values)
    )
    adjusted = demand.reindex(feats.index) / (1 + effect / 100)
    return adjusted.dropna()
