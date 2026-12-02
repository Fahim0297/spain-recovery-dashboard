"""Weather and working-day adjustment, checked on synthetic data with known effects."""

import numpy as np
import pandas as pd
import pytest

from app.weather import (
    WeatherModel,
    complete_month_totals,
    fit,
    monthly_degree_days,
    normalise,
    working_days,
)


def test_degree_days_and_complete_months_only():
    days = pd.date_range("2024-01-01", "2024-02-10", freq="D")
    temp = pd.Series(10.0, index=days)  # 5.5 degrees below the 15.5C heating base, every day
    dd = monthly_degree_days(temp, heating_base=15.5, cooling_base=22)
    assert list(dd.index.astype(str)) == ["2024-01"]  # February is incomplete
    assert dd.loc[pd.Period("2024-01", "M"), "hdd"] == pytest.approx(31 * 5.5)
    assert dd.loc[pd.Period("2024-01", "M"), "cdd"] == 0


def test_complete_month_totals():
    daily = pd.Series(1.0, index=pd.date_range("2024-01-01", "2024-02-27", freq="D"))
    totals = complete_month_totals(daily)
    assert list(totals.index.astype(str)) == ["2024-01"] and totals.iloc[0] == 31


def test_working_days():
    wd = working_days(pd.period_range("2024-01", "2024-02", freq="M"))
    assert list(wd) == [23, 21]


def synthetic(b_hdd=0.07, b_cdd=0.1, months=120, seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.period_range("2012-01", periods=months, freq="M")
    season = np.cos(2 * np.pi * (idx.month - 1) / 12)
    hdd = np.clip(150 * season + rng.normal(0, 25, months), 0, None)
    cdd = np.clip(-100 * season + rng.normal(0, 20, months), 0, None)
    weather = pd.DataFrame({"hdd": hdd, "cdd": cdd}, index=idx)
    wd = working_days(idx).values
    # Each degree-day moves demand by a fixed percentage (compounding, as in the real data).
    demand = pd.Series(20000 * np.exp((b_hdd * hdd + b_cdd * cdd + 0.4 * wd) / 100), index=idx)
    return demand, weather


def test_fit_recovers_known_effects():
    demand, weather = synthetic()
    model = fit(demand, weather)
    assert model.b_hdd == pytest.approx(0.07, abs=0.005)
    assert model.b_cdd == pytest.approx(0.1, abs=0.005)
    assert model.b_wd == pytest.approx(0.4, abs=0.05)
    assert model.r2 > 0.9


def test_fit_skips_excluded_months():
    demand, weather = synthetic()
    exclude = [(pd.Period("2014-01", "M"), pd.Period("2015-12", "M"))]
    assert fit(demand, weather, exclude).n_months < fit(demand, weather).n_months


def test_normalise_removes_weather_swings():
    demand, weather = synthetic()
    adjusted = normalise(demand, weather, fit(demand, weather))
    yoy_raw = (demand / demand.shift(12) - 1).std()
    yoy_adj = (adjusted / adjusted.shift(12) - 1).std()
    assert yoy_adj < 0.2 * yoy_raw


def test_normal_weather_month_is_unchanged():
    idx = pd.period_range("2020-01", periods=24, freq="M")
    weather = pd.DataFrame({"hdd": 100.0, "cdd": 0.0}, index=idx)  # identical every year
    demand = pd.Series(1000.0, index=idx)
    model = WeatherModel(b_hdd=0.1, b_cdd=0.1, b_wd=0.0, r2=1, n_months=24)
    pd.testing.assert_series_equal(normalise(demand, weather, model), demand)
