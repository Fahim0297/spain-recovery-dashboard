"""The Recovery Index: how much of the ground lost in a shock has been recovered.

Each indicator gets a score each month:

    score = 100 * (1 - gap now / worst gap since the shock)

where the gap is the shortfall from the pre-shock baseline (the average of the baseline
window). 0 means "at the worst point since the shock", 100 means "back to the pre-shock
level". Three safeguards:

* the worst gap is never treated as smaller than `floor_multiplier` x the indicator's
  normal year-to-year swing, so an indicator that barely fell cannot produce noisy scores;
* scores are capped at `score_cap`, so one booming indicator cannot hide a lagging one;
* indicators where lower is better (unemployment) are flipped.

Indicator scores are averaged within each group, and groups are combined with the weights
in indicators.yaml. Everything here is pure: data in, numbers out, no network or storage.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from app.config import Indicator, Registry

SEASONAL_SAME_MONTH = {"same_month_baseline", "weather_adjusted"}


# ---------------------------------------------------------------- shock windows


SHOCK_EXCLUSION_MONTHS = 24  # turbulent months after each preset shock, never "normal"
STEADY_INDEX_LOW = 90  # an index that never dipped below this lost little ground overall


def held_steady(indicators_fell: int, index_low: float) -> bool:
    """No real fall to recover from: no scored indicator left its normal range, or the index
    as a whole never dropped below 90 (the same line that marks a lagging indicator)."""
    return indicators_fell == 0 or index_low >= STEADY_INDEX_LOW


def turbulent_periods(registry: Registry) -> tuple[tuple[pd.Period, pd.Period], ...]:
    """The 24 months after each preset shock. They are left out wherever the method needs
    calm months: the weather model and the normal year-to-year swing."""
    return tuple(
        (start, start + SHOCK_EXCLUSION_MONTHS - 1)
        for start in (pd.Period(p.shock, "M") for p in registry.shocks.values())
    )


@dataclass(frozen=True)
class Window:
    key: str
    label: str
    shock: pd.Period  # first month of the shock
    baseline_start: pd.Period
    baseline_end: pd.Period
    turbulent: tuple[tuple[pd.Period, pd.Period], ...] = ()  # skipped when measuring swings
    calm_months: int = 36  # how much calm history measures the normal swing

    def in_freq(self, freq: str) -> Window:
        """The same window expressed in another frequency (for quarterly GDP). The baseline
        ends before the shock's own quarter: a shock in March would otherwise put that
        quarter inside "pre-shock" GDP."""
        if freq == "M":
            return self
        shock = self.shock.asfreq(freq)
        return Window(
            self.key,
            self.label,
            shock,
            self.baseline_start.asfreq(freq),
            min(self.baseline_end.asfreq(freq), shock - 1),
            tuple((a.asfreq(freq), b.asfreq(freq)) for a, b in self.turbulent),
            self.calm_months,
        )


def resolve_window(
    registry: Registry,
    key: str | None = None,
    custom_shock: str | None = None,
    baseline_months: int | None = None,
) -> Window:
    """A preset shock (by key), or a custom shock month with the default baseline length."""
    if custom_shock:
        shock = pd.Period(custom_shock, "M")
        months = baseline_months or registry.index.baseline_months
        return Window(
            "custom",
            f"Custom shock from {shock.strftime('%b %Y')}",
            shock,
            shock - months,
            shock - 1,
            turbulent_periods(registry),
            registry.index.calm_window_months,
        )
    if key is None:
        key, preset = registry.default_shock
    else:
        preset = registry.shocks[key]
    return Window(
        key,
        preset.label,
        pd.Period(preset.shock, "M"),
        pd.Period(preset.baseline[0], "M"),
        pd.Period(preset.baseline[1], "M"),
        turbulent_periods(registry),
        registry.index.calm_window_months,
    )


# ---------------------------------------------------------------- one indicator


class InsufficientData(Exception):
    """The series cannot be scored for this shock; the message says why."""


@dataclass
class Prepared:
    x: pd.Series  # comparable series (seasonal series become % of the same baseline month)
    mu: float  # pre-shock baseline level
    sigma: float  # normal year-to-year swing, in the same units as x


def calm_periods(win: Window, per_year: int) -> list[pd.Period]:
    """The most recent calm periods up to the end of the baseline, enough to fill the calm
    window. A period is calm if neither it nor the period a year earlier falls in the
    turbulent months after a known shock. Without this, Covid would sit inside the window
    used for the 2022 shock and make "normal" swings about five times too wide, so real
    falls would be dismissed as noise."""
    needed = win.calm_months * per_year // 12

    def turbulent(p: pd.Period) -> bool:
        return any(start <= p <= end for start, end in win.turbulent)

    calm, p = [], win.baseline_end
    for _ in range(4 * needed):  # look back at most four windows' worth
        if not (turbulent(p) or turbulent(p - per_year)):
            calm.append(p)
            if len(calm) == needed:
                break
        p -= 1
    return sorted(calm)


def prepare(series: pd.Series, seasonal_same_month: bool, window: Window) -> Prepared:
    """Put a raw series on a comparable footing.

    Raises InsufficientData if there is not enough history before the shock to define a
    baseline and a normal range.
    """
    series = series.dropna().sort_index()
    if series.empty:
        raise InsufficientData("no data")
    freq = series.index.freqstr[0]
    per_year = 4 if freq == "Q" else 12
    win = window.in_freq(freq)
    base_periods = pd.period_range(win.baseline_start, win.baseline_end, freq=freq)
    baseline = series.reindex(base_periods)
    if baseline.notna().sum() < 0.8 * len(base_periods):
        raise InsufficientData("no data for the pre-shock baseline")

    calm = calm_periods(win, per_year)
    if seasonal_same_month:
        same_month = {p.month: v for p, v in baseline.dropna().items()}
        if len(same_month) < 12:
            raise InsufficientData("baseline does not cover every calendar month")
        if min(same_month.values()) <= 0:
            raise InsufficientData("baseline contains months with zero activity")
        after = series[series.index >= win.baseline_start]
        x = pd.Series({p: 100 * v / same_month[p.month] for p, v in after.items()}, dtype=float)
        changes = 100 * (series / series.shift(per_year) - 1)
    else:
        x = series[series.index >= win.baseline_start]
        changes = series - series.shift(per_year)
    # A month with zero activity a year earlier (e.g. hotels shut in 2020) has no % change.
    changes = changes.replace([np.inf, -np.inf], np.nan).reindex(calm).dropna()
    if len(changes) < 2 / 3 * win.calm_months * per_year / 12:  # two-thirds of the calm window
        raise InsufficientData("not enough history to measure normal year-to-year swings")
    sigma = float(changes.std())
    if not np.isfinite(sigma) or sigma <= 0:
        raise InsufficientData("could not measure normal year-to-year swings")
    mu = float(x.reindex(base_periods).mean())
    return Prepared(x=x.sort_index(), mu=mu, sigma=sigma)


def _gap(prep: Prepared, higher_is_better: bool, shock: pd.Period) -> pd.Series:
    """How far below the pre-shock level each value is, from the shock on (positive = worse)."""
    direction = 1 if higher_is_better else -1
    return direction * (prep.mu - prep.x[prep.x.index >= shock])


def score(
    prep: Prepared, higher_is_better: bool, shock: pd.Period, floor_multiplier: float, cap: float
) -> pd.Series:
    """Share of the lost ground recovered, month by month from the shock onwards."""
    gap = _gap(prep, higher_is_better, shock)
    worst = gap.cummax()  # worst gap so far: uses only data available at each point in time
    denominator = np.maximum(worst, floor_multiplier * prep.sigma)
    return (100 * (1 - gap / denominator)).clip(lower=0, upper=cap)


def fell_beyond_normal(
    prep: Prepared, higher_is_better: bool, shock: pd.Period, floor_multiplier: float
) -> bool:
    """Did the indicator ever fall further than its normal swing after the shock?

    The same test the score uses to tell a real fall from noise, so a month with no real
    fall is not described as a recovery.
    """
    gap = _gap(prep, higher_is_better, shock)
    return bool((gap > floor_multiplier * prep.sigma).any())


def change_vs_baseline(prep: Prepared, seasonal_same_month: bool, compare_as: str) -> pd.Series:
    """How far each value is from the pre-shock baseline, in % or in points."""
    if seasonal_same_month:
        return prep.x - 100  # already % of the baseline month
    if compare_as == "points":
        return prep.x - prep.mu
    return 100 * (prep.x / prep.mu - 1)


# ---------------------------------------------------------------- combining


@dataclass
class Combined:
    index: pd.Series  # the composite, only for months where every group has data
    groups: pd.DataFrame  # one column per group
    coverage: pd.Series  # how many indicators contributed each month


def combine(
    scores: dict[str, pd.Series],
    group_of: dict[str, str],
    group_weights: dict[str, float],
    carry_forward: int,
) -> Combined:
    """Average indicators within groups, then weight the groups.

    A published value stands in for up to `carry_forward` later months (sources publish
    with different delays). A month is included only when every group has data; groups
    with no indicator history at all (e.g. before 2015 for some series) are left out and
    the remaining weights are rescaled.
    """
    if not scores:
        empty = pd.Series(dtype=float)
        return Combined(empty, pd.DataFrame(), empty)
    frame = pd.DataFrame(scores).sort_index()
    full = pd.period_range(frame.index.min(), frame.index.max(), freq="M")
    frame = frame.reindex(full).ffill(limit=carry_forward)

    groups = {}
    for group in group_weights:
        cols = [c for c in frame if group_of[c] == group]
        if cols:
            groups[group] = frame[cols].mean(axis=1)
    group_frame = pd.DataFrame(groups)
    weights = pd.Series({g: group_weights[g] for g in group_frame})

    complete = group_frame.notna().all(axis=1)
    weighted = group_frame.mul(weights, axis=1).sum(axis=1) / weights.sum()
    return Combined(
        index=weighted[complete], groups=group_frame, coverage=frame.notna().sum(axis=1)
    )


# ---------------------------------------------------------------- full computation


@dataclass
class IndicatorResult:
    indicator: Indicator
    prepared: Prepared | None
    scores: pd.Series = field(default_factory=lambda: pd.Series(dtype=float))
    change: pd.Series = field(default_factory=lambda: pd.Series(dtype=float))
    reason: str = ""  # why the indicator is not available for this shock
    fell: bool = False  # fell further than its normal swing at some point after the shock

    @property
    def available(self) -> bool:
        return self.prepared is not None and not self.scores.empty


@dataclass
class Validation:
    gdp_scores: pd.Series
    index_quarterly: pd.Series
    correlation: float | None  # None when GDP did not really fall or there are too few quarters
    quarters: int
    gdp_change: pd.Series  # % against the pre-shock level, from the shock on
    gdp_fell: bool  # fell further than its normal swing, the same test as the indicators
    compared: pd.DataFrame  # the quarters compared: columns "index" and "gdp"


@dataclass
class HardestHit:
    """The indicator that moved furthest outside its normal range after the shock."""

    indicator: Indicator
    prepared: Prepared
    severity: float  # worst gap in units of the normal range (2 x normal swing); above 1 = real
    worst_period: pd.Period
    change: pd.Series  # against the pre-shock level, in display units, from the baseline on


@dataclass
class RecoveryResult:
    window: Window
    index: Combined
    sentiment: Combined
    indicators: dict[str, IndicatorResult]
    validation: Validation | None
    hardest_hit: HardestHit | None = None

    def momentum(self, months: int = 3, threshold: float = 1.0) -> dict | None:
        """Pace (change over the last few months) and direction of the index."""
        idx = self.index.index.dropna()
        if len(idx) <= months:
            return None
        pace = float(idx.iloc[-1] - idx.iloc[-1 - months])
        direction = "up" if pace > threshold else "down" if pace < -threshold else "flat"
        return {"months": months, "change": pace, "direction": direction}


def _score_indicator(
    ind: Indicator, series: pd.Series, window: Window, registry: Registry
) -> IndicatorResult:
    seasonal = ind.seasonal in SEASONAL_SAME_MONTH
    try:
        prep = prepare(series, seasonal, window)
    except InsufficientData as exc:
        return IndicatorResult(ind, None, reason=str(exc))
    shock = window.in_freq(prep.x.index.freqstr[0]).shock
    floor = registry.index.floor_multiplier
    s = score(prep, ind.higher_is_better, shock, floor, registry.index.score_cap)
    return IndicatorResult(
        ind,
        prep,
        s,
        change_vs_baseline(prep, seasonal, ind.compare_as),
        fell=fell_beyond_normal(prep, ind.higher_is_better, shock, floor),
    )


def compute(registry: Registry, data: dict[str, pd.Series], window: Window) -> RecoveryResult:
    """Score every index and sentiment indicator for one shock window and combine them."""
    weights = {k: g.weight for k, g in registry.groups.items()}
    results: dict[str, IndicatorResult] = {}
    for ind in registry.by_role("index") + registry.by_role("sentiment"):
        if ind.id in data:
            results[ind.id] = _score_indicator(ind, data[ind.id], window, registry)

    def combined(role: str) -> Combined:
        picked = {
            i.id: results[i.id].scores
            for i in registry.by_role(role)
            if i.id in results and results[i.id].available
        }
        group_of = {i.id: i.group for i in registry.by_role(role)}
        return combine(picked, group_of, weights, registry.index.carry_forward_months)

    index = combined("index")
    sentiment = combined("sentiment")
    validation = _validate(registry, data, window, index.index)
    hit = hardest_hit(registry, data, window, results, index.index)
    return RecoveryResult(window, index, sentiment, results, validation, hit)


HIT_WINDOW_MONTHS = 24  # the hardest hit is looked for in the two years after the shock


def hardest_hit(
    registry: Registry,
    data: dict[str, pd.Series],
    window: Window,
    results: dict,
    index: pd.Series | None = None,
) -> HardestHit | None:
    """Pick the indicator that moved furthest outside its normal range after the shock.

    Each fall is measured in units of the indicator's own normal range, which makes a 3-point
    rise in unemployment comparable with a 20% fall in hotel stays. Only the two years after
    the shock count, so a later shock is not picked up, unless the index's own low came later
    (a month chosen well before a shock), in which case the window stretches to cover it so
    this agrees with the headline. The scored indicators come first;
    the risks (inflation, bond spread) are picked only if no scored indicator really fell,
    which is how a price shock such as 2022 shows. Chosen from the data, so it works for any
    month, not just the presets.
    """
    floor = registry.index.floor_multiplier
    months = HIT_WINDOW_MONTHS
    if index is not None and not index.dropna().empty:
        months = max(months, (index.idxmin() - window.shock).n + 3)

    def measure(ind: Indicator) -> HardestHit | None:
        seasonal = ind.seasonal in SEASONAL_SAME_MONTH
        r = results.get(ind.id)
        if r is not None:
            if not r.available:
                return None
            prep = r.prepared
        elif ind.id in data:
            try:
                prep = prepare(data[ind.id], seasonal, window)
            except InsufficientData:
                return None
        else:
            return None
        if not prep.sigma > 0:
            return None
        shock = window.in_freq(prep.x.index.freqstr[0]).shock
        gap = _gap(prep, ind.higher_is_better, shock).dropna()
        gap = gap[gap.index < shock + months]
        if gap.empty:
            return None
        severity = float(gap.max() / (floor * prep.sigma))
        change = change_vs_baseline(prep, seasonal, ind.compare_as)
        return HardestHit(ind, prep, severity, gap.idxmax(), change)

    def biggest(role: str) -> HardestHit | None:
        found = [h for ind in registry.by_role(role) if (h := measure(ind)) is not None]
        return max(found, key=lambda h: h.severity, default=None)

    scored = biggest("index")
    if scored is not None and scored.severity > 1:
        return scored
    risk = biggest("risk")
    if risk is not None and risk.severity > 1:
        return risk
    return scored  # nothing left its normal range: the closest any indicator came


def _validate(
    registry: Registry, data: dict[str, pd.Series], window: Window, index: pd.Series
) -> Validation | None:
    """Score GDP with the same method and compare it with the index, quarter by quarter."""
    gdp_ind = next(iter(registry.by_role("validation")), None)
    if gdp_ind is None or gdp_ind.id not in data or index.empty:
        return None
    try:
        prep = prepare(data[gdp_ind.id], False, window)
    except InsufficientData:
        return None
    shock = window.in_freq("Q").shock
    floor = registry.index.floor_multiplier
    gdp = score(prep, True, shock, floor, registry.index.score_cap)
    fell = fell_beyond_normal(prep, True, shock, floor)
    quarterly = index.groupby(index.index.asfreq("Q")).mean()
    horizon = window.in_freq("Q").shock + registry.index.validation_quarters
    both = pd.concat([quarterly, gdp], axis=1, keys=["index", "gdp"]).dropna()
    both = both[both.index < horizon]
    corr = None
    if fell and len(both) >= 4 and both["gdp"].std() > 0 and both["index"].std() > 0:
        corr = float(both["index"].corr(both["gdp"]))
    change = change_vs_baseline(prep, False, "percent")
    return Validation(
        gdp_scores=gdp,
        index_quarterly=quarterly,
        correlation=corr,
        quarters=len(both),
        gdp_change=change[change.index >= shock],
        gdp_fell=fell,
        compared=both,
    )
