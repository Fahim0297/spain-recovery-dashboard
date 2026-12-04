"""The Recovery Index maths, on small synthetic series where the right answer is known."""

from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from app.config import load_registry
from app.recovery import (
    InsufficientData,
    Window,
    calm_periods,
    change_vs_baseline,
    combine,
    compute,
    fell_beyond_normal,
    prepare,
    resolve_window,
    score,
)

SHOCK = pd.Period("2020-03", "M")
WINDOW = Window("test", "Test shock", SHOCK, pd.Period("2019-03", "M"), pd.Period("2020-02", "M"))


def monthly(start, values):
    return pd.Series(
        values, index=pd.period_range(start, periods=len(values), freq="M"), dtype=float
    )


def wiggly_history(level=100.0, months=60, amplitude=1.0):
    """A calm pre-shock history ending Feb 2020, with small swings so 'normal' is measurable."""
    idx = pd.period_range(end="2020-02", periods=months, freq="M")
    return pd.Series(level + amplitude * np.sin(np.arange(months)), index=idx)


def with_path(history, path):
    """Append a post-shock path starting March 2020."""
    return pd.concat([history, monthly("2020-03", path)])


# ---------- scoring ----------


def test_halfway_back_scores_about_50():
    s = with_path(wiggly_history(), [80, 90])  # fell 20, recovered 10
    prep = prepare(s, False, WINDOW)
    scores = score(prep, True, SHOCK, floor_multiplier=2, cap=110)
    assert scores.iloc[0] == pytest.approx(0, abs=1)  # worst point so far
    assert scores.iloc[1] == pytest.approx(50, abs=3)  # half the lost ground back


def test_lower_is_better_is_flipped():
    s = with_path(wiggly_history(level=14, amplitude=0.1), [20, 17])  # unemployment up 6, back 3
    prep = prepare(s, False, WINDOW)
    scores = score(prep, False, SHOCK, floor_multiplier=2, cap=110)
    assert scores.iloc[0] == pytest.approx(0, abs=1)
    assert scores.iloc[1] == pytest.approx(50, abs=3)


def test_cap_limits_overshoot():
    s = with_path(wiggly_history(), [80, 140])
    prep = prepare(s, False, WINDOW)
    assert score(prep, True, SHOCK, 2, cap=110).iloc[-1] == 110


def test_small_dip_is_measured_against_normal_swings():
    # Without the floor, any dip is "the worst point so far" and scores 0. With it, a dip
    # smaller than twice the normal swing is scored against that normal swing instead.
    s = with_path(wiggly_history(), [99.9])
    prep = prepare(s, False, WINDOW)
    gap = prep.mu - 99.9
    assert 0 < gap < 2 * prep.sigma
    expected = 100 * (1 - gap / (2 * prep.sigma))
    assert score(prep, True, SHOCK, floor_multiplier=2, cap=110).iloc[0] == pytest.approx(expected)
    assert expected > 50


def test_real_fall_is_told_apart_from_normal_swings():
    hist = wiggly_history()
    small = prepare(with_path(hist, [99.9, 100.5]), False, WINDOW)  # within normal swings
    big = prepare(with_path(hist, [80, 95]), False, WINDOW)
    assert not fell_beyond_normal(small, True, SHOCK, floor_multiplier=2)
    assert fell_beyond_normal(big, True, SHOCK, floor_multiplier=2)
    # For unemployment a rise is the fall
    rates = wiggly_history(level=14, amplitude=0.1)
    assert fell_beyond_normal(prepare(with_path(rates, [17]), False, WINDOW), False, SHOCK, 2)
    assert not fell_beyond_normal(prepare(with_path(rates, [11]), False, WINDOW), False, SHOCK, 2)


def test_score_uses_only_past_data():
    """Adding later months must not change earlier scores (no look-ahead)."""
    hist = wiggly_history()
    short = score(prepare(with_path(hist, [80, 90]), False, WINDOW), True, SHOCK, 2, 110)
    long = score(prepare(with_path(hist, [80, 90, 60, 95]), False, WINDOW), True, SHOCK, 2, 110)
    pd.testing.assert_series_equal(short, long.iloc[:2])


# ---------- seasonality and units ----------


def test_seasonal_series_compared_with_same_month():
    pattern = [50, 60, 80, 100, 120, 150, 200, 210, 140, 100, 70, 60]  # strong seasonality
    years = 6
    values = [v * (1 + 0.01 * np.sin(i)) for i, v in enumerate(pattern * years)]
    hist = pd.Series(values, index=pd.period_range(end="2020-02", periods=12 * years, freq="M"))
    march_baseline = hist[pd.Period("2019-03", "M")]
    s = with_path(hist, [march_baseline * 0.5])  # March 2020 at half its baseline March level
    prep = prepare(s, True, WINDOW)
    assert prep.x[SHOCK] == pytest.approx(50, abs=1)
    assert change_vs_baseline(prep, True, "percent")[SHOCK] == pytest.approx(-50, abs=1)


def test_change_in_points_for_rates():
    s = with_path(wiggly_history(level=14, amplitude=0.1), [10])
    prep = prepare(s, False, WINDOW)
    assert change_vs_baseline(prep, False, "points").iloc[-1] == pytest.approx(-4, abs=0.2)


def test_zero_months_a_year_earlier_do_not_break_normal_range():
    hist = wiggly_history(months=72).copy()
    hist[pd.Period("2018-04", "M")] = 0  # e.g. hotels shut
    prepare(hist, True, WINDOW)  # must not raise or return infinite swings


# ---------- not enough data ----------


def test_no_baseline_data():
    with pytest.raises(InsufficientData, match="baseline"):
        prepare(monthly("2020-06", [1, 2, 3]), False, WINDOW)


def test_too_little_history_for_normal_range():
    with pytest.raises(InsufficientData, match="normal"):
        prepare(wiggly_history(months=14), False, WINDOW)


# ---------- combining ----------


def test_groups_weighted_equally_regardless_of_size():
    scores = {
        "a1": monthly("2020-03", [100]),
        "a2": monthly("2020-03", [0]),
        "b1": monthly("2020-03", [100]),
    }
    groups = {"a1": "A", "a2": "A", "b1": "B"}
    result = combine(scores, groups, {"A": 0.5, "B": 0.5}, carry_forward=3)
    assert result.index.iloc[0] == pytest.approx(75)  # A = 50, B = 100


def test_carry_forward_fills_publication_lags():
    scores = {"fast": monthly("2020-03", [10, 20, 30]), "slow": monthly("2020-03", [50])}
    result = combine(scores, {"fast": "A", "slow": "B"}, {"A": 0.5, "B": 0.5}, carry_forward=3)
    assert len(result.index) == 3
    assert result.index.iloc[-1] == pytest.approx((30 + 50) / 2)


def test_month_dropped_when_a_group_has_no_recent_data():
    scores = {"fast": monthly("2020-03", [10, 20, 30, 40, 50]), "slow": monthly("2020-03", [50])}
    result = combine(scores, {"fast": "A", "slow": "B"}, {"A": 0.5, "B": 0.5}, carry_forward=1)
    assert list(result.index.index.astype(str)) == ["2020-03", "2020-04"]


def test_missing_group_reweights_remaining_groups():
    scores = {"a": monthly("2020-03", [40])}
    result = combine(scores, {"a": "A", "b": "B"}, {"A": 0.5, "B": 0.5}, carry_forward=3)
    assert result.index.iloc[0] == pytest.approx(40)


# ---------- windows and end-to-end ----------


def test_custom_window_uses_twelve_months_before():
    w = resolve_window(load_registry(), custom_shock="2024-10")
    assert (w.baseline_start, w.baseline_end) == (
        pd.Period("2023-10", "M"),
        pd.Period("2024-09", "M"),
    )


def test_compute_end_to_end_on_synthetic_data():
    registry = load_registry()
    data = {}
    for ind in registry.by_role("index") + registry.by_role("sentiment"):
        base = 14.0 if not ind.higher_is_better else 100.0
        fall, back = (6, 3) if not ind.higher_is_better else (-20, -10)
        data[ind.id] = with_path(
            wiggly_history(level=base, months=72, amplitude=0.5), [base + fall, base + back]
        )
    result = compute(registry, data, WINDOW)
    assert result.index.index.iloc[-1] == pytest.approx(50, abs=5)
    assert result.sentiment.index.iloc[-1] == pytest.approx(50, abs=5)
    assert all(r.available for r in result.indicators.values())


def test_normal_swing_skips_turbulent_months():
    """A turbulent stretch (here a made-up crash) inside the calm window must not widen the
    normal range: the window reaches further back for calm months instead."""
    idx = pd.period_range("2010-01", "2021-12", freq="M")
    rng = np.random.default_rng(0)
    level = 100 + np.cumsum(rng.normal(0, 0.3, len(idx)))
    series = pd.Series(level, index=idx)
    series[pd.Period("2018-03", "M") : pd.Period("2019-02", "M")] *= 0.6  # the crash
    crash = (pd.Period("2018-03", "M"), pd.Period("2020-02", "M"))
    window = Window(
        "t", "t", pd.Period("2021-01", "M"), pd.Period("2020-01", "M"), pd.Period("2020-12", "M")
    )
    naive = prepare(series, False, window)
    careful = prepare(series, False, replace(window, turbulent=(crash,)))
    assert careful.sigma < naive.sigma / 5
    calm = calm_periods(replace(window, turbulent=(crash,)), 12)
    # Dec 2020 is skipped too: a year earlier (Dec 2019) is turbulent
    assert len(calm) == 36 and calm[-1] == pd.Period("2018-02", "M")
    assert not any(crash[0] <= p <= crash[1] or crash[0] <= p - 12 <= crash[1] for p in calm)


def test_quarterly_baseline_ends_before_the_shock_quarter():
    """Covid began in March 2020: Q1 2020 is the shock quarter, not pre-shock GDP."""
    q = resolve_window(load_registry(), "covid_2020").in_freq("Q")
    assert q.shock == pd.Period("2020Q1", "Q")
    assert q.baseline_start == pd.Period("2019Q1", "Q") and q.baseline_end == pd.Period(
        "2019Q4", "Q"
    )
    q = resolve_window(load_registry(), "gfc_2008").in_freq("Q")  # Sep 2008: baseline was 2007
    assert q.baseline_end == pd.Period("2007Q4", "Q")
