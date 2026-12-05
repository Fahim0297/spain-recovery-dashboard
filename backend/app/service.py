"""Turns cached data and Recovery Index results into the responses the API serves.

Results are cached in memory and recomputed only after a data refresh, so page loads are
fast. Only one refresh runs at a time.
"""

from __future__ import annotations

import math
import os
import re
import threading
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from app import schemas
from app.config import Indicator, Registry, load_registry
from app.inputs import Inputs, load_inputs
from app.pulse import WINDOW_DAYS, electricity_pulse
from app.recovery import (
    SEASONAL_SAME_MONTH,
    IndicatorResult,
    Prepared,
    RecoveryResult,
    Window,
    compute,
    held_steady,
    resolve_window,
)
from app.refresh import Outcome, refresh_all
from app.robustness import shock_path, weight_sensitivity
from app.store import DEFAULT_DB, Store

GRACE_DAYS = 10  # allowance after the expected release date before data counts as late
EARLIEST_CUSTOM_SHOCK = pd.Period("2003-01", "M")  # needs 3 calm years of history first
MONTH_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
BARELY_RECOVERED = 25  # GDP score below this after its low: less than a quarter of the ground back
WEATHER_LAG_DAYS = 5  # Open-Meteo's archive runs a few days behind today


class InvalidShock(ValueError):
    pass


def _fmt(period) -> str:
    if isinstance(period, pd.Timestamp):
        return period.strftime("%Y-%m-%d")
    return str(period)


def _num(value) -> float | None:
    return None if value is None or pd.isna(value) or not np.isfinite(value) else float(value)


def _strength(correlation: float) -> str:
    """How well the index and GDP agree: the wording used by the GDP check."""
    return "strong" if correlation >= 0.8 else "moderate" if correlation >= 0.5 else "weak"


def _agreement(v) -> str:
    """One or two words for the GDP check of a shock, for the comparison across shocks."""
    if v is None:
        return "No GDP data"
    if not v.gdp_fell:
        return "GDP never fell"
    if v.quarters < 4:
        return "Too early to tell"
    if v.correlation is None:
        return "GDP fell later"
    return _strength(v.correlation).capitalize()


def _weak_match_reason(compared: pd.DataFrame) -> str:
    """Why the index and GDP disagree, from the quarters compared."""
    gdp, index = compared["gdp"], compared["index"]
    gdp_best = gdp[gdp.idxmin() :].max()  # best GDP score after its low
    if gdp_best < BARELY_RECOVERED:
        index_best = index[index.idxmin() :].max()
        return (
            "GDP had barely started to recover in that time: after its low, its score never "
            f"rose above {math.ceil(gdp_best)}, while the index climbed to {index_best:.0f}."
        )
    return "The index and GDP moved differently over these quarters."


def _points(series: pd.Series) -> list[schemas.Point]:
    return [schemas.Point(period=_fmt(p), value=_num(v)) for p, v in series.items()]


class DashboardService:
    def __init__(self, registry: Registry, store: Store, client_factory=None) -> None:
        self.registry = registry
        self.store = store
        self.client_factory = client_factory  # tests inject a fake HTTP client
        self.refreshing = False
        self.last_refresh: str | None = None
        self._lock = threading.Lock()
        # Results are cached per data version: a result still being computed when a refresh
        # lands is stored under the old version and never served afterwards.
        self._version = 0
        self._cache: dict = {}

    @classmethod
    def default(cls) -> DashboardService:
        store = Store(Path(os.getenv("RECOVERY_DB", str(DEFAULT_DB))))
        if store.is_empty():
            store.seed_from_snapshot()
        return cls(load_registry(), store)

    # ------------------------------------------------------------ cached computation

    def _inputs(self) -> Inputs:
        key = ("inputs", self._version)
        if key not in self._cache:
            self._cache[key] = load_inputs(self.registry, self.store)
        return self._cache[key]

    def _result(self, window: Window) -> RecoveryResult:
        key = ("result", window.key, str(window.shock), self._version)
        if key not in self._cache:
            self._cache[key] = compute(self.registry, self._inputs().series, window)
        return self._cache[key]

    def window(self, shock: str | None = None, custom: str | None = None) -> Window:
        if custom:
            if not MONTH_PATTERN.match(custom):
                raise InvalidShock("custom shock must be a month like 2025-04")
            month = pd.Period(custom, "M")
            latest = self._latest_month()
            if not EARLIEST_CUSTOM_SHOCK <= month <= latest:
                raise InvalidShock(
                    f"custom shock must be between {EARLIEST_CUSTOM_SHOCK} and {latest}, "
                    "the latest month with data"
                )
            return resolve_window(self.registry, custom_shock=custom)
        if shock and shock not in self.registry.shocks:
            raise KeyError(shock)
        return resolve_window(self.registry, shock)

    def _latest_month(self) -> pd.Period:
        """The latest month the index has a value for (every category has data)."""
        index = self._result(resolve_window(self.registry)).index.index
        return index.index[-1] if not index.empty else pd.Period(date.today(), "M")

    def custom_range(self) -> schemas.CustomRangeOut:
        return schemas.CustomRangeOut(
            earliest=str(EARLIEST_CUSTOM_SHOCK), latest=str(self._latest_month())
        )

    # ------------------------------------------------------------ robustness

    def compare(self, extra: Window | None = None) -> schemas.CompareOut:
        """Every preset shock (plus a chosen month, if any), lined up by months since the shock."""
        windows = [self.window(shock=key) for key, _ in self.registry.shocks_newest_first()]
        if extra is not None and extra.key == "custom":
            windows.append(extra)
        return schemas.CompareOut(shocks=[self._shock_path(w) for w in windows])

    def _shock_path(self, window: Window) -> schemas.ShockPathOut:
        result = self._result(window)
        p = shock_path(result)
        return schemas.ShockPathOut(
            key=window.key,
            label=window.label,
            shock=_fmt(window.shock),
            preset=window.key != "custom",
            default=window.key == self.registry.default_shock[0],
            steady=held_steady(p.indicators_fell, float(p.path.min())) if len(p.path) else True,
            indicators_fell=p.indicators_fell,
            indicators_scored=p.indicators_scored,
            path=[schemas.MonthPoint(month=int(m), value=_num(v)) for m, v in p.path.items()],
            after_1y=_num(p.readings[12]),
            after_2y=_num(p.readings[24]),
            after_5y=_num(p.readings[60]),
            latest=_num(p.path.iloc[-1]) if len(p.path) else None,
            latest_period=_fmt(window.shock + int(p.path.index[-1])) if len(p.path) else None,
            gdp_quarters_back=p.gdp_quarters_back,
            gdp_fell_below=p.gdp_fell_below,
            gdp_correlation=_num(result.validation.correlation) if result.validation else None,
            gdp_agreement=_agreement(result.validation),
        )

    def sensitivity(self, window: Window) -> schemas.SensitivityOut:
        """The index recomputed under other category weights, for the chosen shock."""
        s = self.registry.sensitivity
        result = weight_sensitivity(self._result(window), self.registry)
        empty = schemas.SensitivityOut(
            weightings=0,
            min_weight=s.min_weight,
            max_weight=s.max_weight,
            step=s.step,
            latest_period=None,
            latest_low=None,
            latest_high=None,
            latest_equal=None,
            band=[],
            schemes=[],
        )
        if result is None or result.equal.empty:
            return empty
        return schemas.SensitivityOut(
            weightings=result.weightings,
            min_weight=s.min_weight,
            max_weight=s.max_weight,
            step=s.step,
            latest_period=_fmt(result.equal.index[-1]),
            latest_low=_num(result.low.iloc[-1]),
            latest_high=_num(result.high.iloc[-1]),
            latest_equal=_num(result.equal.iloc[-1]),
            band=[
                schemas.BandPoint(
                    period=_fmt(p),
                    low=float(result.low[p]),
                    high=float(result.high[p]),
                    equal=float(result.equal[p]),
                )
                for p in result.equal.index
            ],
            schemes=[
                schemas.WeightSchemeOut(
                    label=sc.label,
                    kind=sc.kind,
                    weights=sc.weights,
                    latest=_num(sc.index.iloc[-1]),
                    correlation=_num(sc.correlation),
                )
                for sc in result.schemes
            ],
        )

    # ------------------------------------------------------------ freshness

    def _fetch_status(self, series_id: str) -> dict:
        status = self.store.fetch_status(series_id)
        if status["last_attempt"] is None:
            # Electricity is stored as _raw and _daily; until the first live refresh only the
            # snapshot entries for those carry a fetch log.
            status = self.store.fetch_status(f"{series_id}_raw")
        return status

    def _freshness(
        self, series_id: str, latest, frequency: str, lag_days: int, today: date | None = None
    ) -> schemas.Freshness:
        today = today or date.today()
        st = self._fetch_status(series_id)
        if latest is None:
            return schemas.Freshness(
                latest_period=None,
                next_expected=None,
                last_success=st["last_success"],
                last_attempt_ok=st["last_attempt_ok"],
                last_error=st["last_error"],
                status="missing",
            )
        if frequency == "daily":
            next_date = pd.Timestamp(latest).date() + timedelta(days=1 + lag_days)
        else:
            next_date = (latest + 1).end_time.date() + timedelta(days=lag_days)
        if st["last_attempt_ok"] is False:
            status = "stale"
        elif today > next_date + timedelta(days=GRACE_DAYS):
            status = "late"
        else:
            status = "ok"
        return schemas.Freshness(
            latest_period=_fmt(latest),
            next_expected=next_date.isoformat(),
            last_success=st["last_success"],
            last_attempt_ok=st["last_attempt_ok"],
            last_error=st["last_error"],
            status=status,
        )

    def _indicator_freshness(self, ind: Indicator) -> schemas.Freshness:
        series = self._inputs().series.get(ind.id, pd.Series(dtype=float))
        latest = series.index[-1] if not series.empty else None
        frequency = "monthly" if ind.seasonal == "weather_adjusted" else ind.frequency
        return self._freshness(ind.id, latest, frequency, ind.typical_lag_days)

    # ------------------------------------------------------------ recovery

    def _summary(self, ind: Indicator, result: RecoveryResult) -> schemas.IndicatorSummary:
        r = result.indicators.get(ind.id)
        data = self._inputs().series.get(ind.id, pd.Series(dtype=float))
        latest_period = latest_value = latest_score = change = None
        if r is not None and r.available:
            period = r.scores.index[-1]
            latest_period, latest_score = _fmt(period), _num(r.scores.iloc[-1])
            latest_value = _num(data.get(period))
            change = _num(r.change.get(period))
        elif not data.empty:
            latest_period, latest_value = _fmt(data.index[-1]), _num(data.iloc[-1])
        return schemas.IndicatorSummary(
            id=ind.id,
            name=ind.name,
            role=ind.role,
            group=ind.group,
            unit=ind.unit,
            compare_as=ind.compare_as,
            higher_is_better=ind.higher_is_better,
            why=ind.why,
            source_url=ind.source_url,
            available=bool(r and r.available),
            reason=self._reason(ind, r),
            latest_period=latest_period,
            latest_value=latest_value,
            latest_score=latest_score,
            change_vs_baseline=change,
            fell_beyond_normal=r.fell if r is not None and r.available else None,
            freshness=self._indicator_freshness(ind),
        )

    @staticmethod
    def _reason(ind: Indicator, r: IndicatorResult | None) -> str | None:
        if ind.role not in ("index", "sentiment"):
            return "not scored: shown for context"
        if r is None:
            return "no data"
        return r.reason or None

    def recovery(self, window: Window) -> schemas.RecoveryOut:
        result = self._result(window)
        index = result.index.index
        scored = self.registry.by_role("index")
        headline = None
        if not index.empty:
            m = result.momentum()
            available = [
                r for i in scored if (r := result.indicators.get(i.id)) is not None and r.available
            ]
            fell = sum(r.fell for r in available)
            headline = schemas.Headline(
                value=float(index.iloc[-1]),
                period=_fmt(index.index[-1]),
                worst_value=float(index.min()),
                worst_period=_fmt(index.idxmin()),
                momentum=schemas.Momentum(**m) if m else None,
                indicators_used=int(result.index.coverage.get(index.index[-1], 0)),
                indicators_total=len(scored),
                indicators_scored=len(available),
                indicators_fell=fell,
                steady=held_steady(fell, float(index.min())),
            )
        groups = []
        for key, group in self.registry.groups.items():
            series = (
                result.index.groups[key].reindex(index.index)
                if key in result.index.groups
                else pd.Series(dtype=float)
            )
            groups.append(
                schemas.GroupOut(
                    id=key,
                    name=group.name,
                    weight=group.weight,
                    latest=_num(series.iloc[-1]) if not series.empty else None,
                    series=_points(series),
                )
            )
        sent = result.sentiment.index
        return schemas.RecoveryOut(
            window=self._window_out(window),
            headline=headline,
            index=_points(index),
            groups=groups,
            sentiment=schemas.SignalOut(
                value=_num(sent.iloc[-1]) if not sent.empty else None,
                period=_fmt(sent.index[-1]) if not sent.empty else None,
                series=_points(sent),
            ),
            validation=self._validation(result),
            hardest_hit=self._hardest_hit(result),
            indicators=[
                self._summary(i, result) for i in scored + self.registry.by_role("sentiment")
            ],
            weather_note=self._inputs().weather_note,
        )

    def _hardest_hit(self, result: RecoveryResult) -> schemas.HardestHitOut | None:
        h = result.hardest_hit
        if h is None:
            return None
        ind = h.indicator
        change = h.change.dropna()
        return schemas.HardestHitOut(
            id=ind.id,
            name=ind.name,
            role=ind.role,
            unit=ind.unit,
            compare_as=ind.compare_as,
            higher_is_better=ind.higher_is_better,
            why=ind.why,
            left_normal_range=h.severity > 1,
            times_normal_range=round(h.severity, 1),
            worst_period=_fmt(h.worst_period),
            worst_change=_num(h.change.get(h.worst_period)),
            latest_period=_fmt(change.index[-1]) if not change.empty else None,
            latest_change=_num(change.iloc[-1]) if not change.empty else None,
            normal_range=self._normal_range(ind, h.prepared),
            series=_points(change),
        )

    @staticmethod
    def _window_out(window: Window) -> schemas.WindowOut:
        return schemas.WindowOut(
            key=window.key,
            label=window.label,
            shock=_fmt(window.shock),
            baseline_start=_fmt(window.baseline_start),
            baseline_end=_fmt(window.baseline_end),
        )

    @staticmethod
    def _validation(result: RecoveryResult) -> schemas.ValidationOut | None:
        v = result.validation
        if v is None:
            return None
        if not v.gdp_fell:
            note = (
                "GDP never fell further than its normal year-to-year swing, so there is no "
                "recovery to compare."
            )
        elif v.quarters < 4:
            note = f"Only {v.quarters} quarters of GDP so far, too few to compare."
        elif v.correlation is None:
            note = (
                f"GDP held steady over the first {v.quarters} quarters compared; its fall came "
                "later, so the two cannot be checked against each other."
            )
        else:
            corr = f"{v.correlation:.2f}".replace("-", "\u2212")
            note = (
                f"{_strength(v.correlation).capitalize()} agreement with GDP scored the same way "
                f"over the first {v.quarters} quarters after the shock (correlation\u00a0{corr})."
            )
            if _strength(v.correlation) == "weak":
                note += " " + _weak_match_reason(v.compared)
        start = result.window.in_freq("Q").shock
        change = v.gdp_change.dropna()
        return schemas.ValidationOut(
            correlation=_num(v.correlation),
            strength=None if v.correlation is None else _strength(v.correlation),
            quarters=v.quarters,
            note=note,
            gdp_fell=v.gdp_fell,
            gdp_change=_num(change.iloc[-1]) if not change.empty else None,
            gdp_period=_fmt(change.index[-1]) if not change.empty else None,
            gdp=_points(v.gdp_scores[v.gdp_scores.index >= start]),
            index=_points(v.index_quarterly[v.index_quarterly.index >= start]),
        )

    def indicator_detail(self, indicator_id: str, window: Window) -> schemas.IndicatorDetail:
        ind = self.registry.get(indicator_id)  # KeyError -> 404
        result = self._result(window)
        data = self._inputs().series.get(ind.id, pd.Series(dtype=float))
        raw = self.store.load(f"{ind.id}_raw") if ind.seasonal == "weather_adjusted" else data
        r = result.indicators.get(ind.id)
        start = window.baseline_start
        if not data.empty and data.index.freqstr.startswith("Q"):
            start = start.asfreq("Q")
        data = data[data.index >= start]
        series = [
            schemas.IndicatorPoint(
                period=_fmt(p),
                value=_num(v),
                raw=_num(raw.get(p)),
                score=_num(r.scores.get(p)) if r and r.available else None,
                change_vs_baseline=_num(r.change.get(p)) if r and r.available else None,
            )
            for p, v in data.items()
        ]
        prepared = r.prepared if r else None
        return schemas.IndicatorDetail(
            summary=self._summary(ind, result),
            baseline=_num(prepared.mu) if prepared else None,
            normal_swing=_num(prepared.sigma) if prepared else None,
            normal_range=self._normal_range(ind, prepared),
            series=series,
        )

    def _normal_range(self, ind: Indicator, prepared: Prepared | None) -> float | None:
        """The band the dashboard shades as "normal": 2x the normal swing, expressed in the
        same units as the change against the baseline (points, or % of the baseline)."""
        if prepared is None:
            return None
        width = self.registry.index.floor_multiplier * prepared.sigma
        if ind.seasonal in SEASONAL_SAME_MONTH or ind.compare_as == "points":
            return _num(width)
        return _num(100 * width / prepared.mu) if prepared.mu else None

    # ------------------------------------------------------------ context panels

    def _context_item(self, ind: Indicator, window: Window) -> schemas.ContextItem:
        data = self.store.load(ind.id)
        if data.empty:
            return schemas.ContextItem(
                id=ind.id,
                name=ind.name,
                role=ind.role,
                unit=ind.unit,
                compare_as=ind.compare_as,
                why=ind.why,
                source_url=ind.source_url,
                latest_period=None,
                latest_value=None,
                change_vs_year_ago=None,
                change_vs_baseline=None,
                target=ind.target,
                note=None,
                freshness=self._freshness(ind.id, None, ind.frequency, ind.typical_lag_days),
                series=[],
            )
        latest_p, latest = data.index[-1], float(data.iloc[-1])
        freq = data.index.freqstr[0]  # "M" or "Q"
        per_year = 4 if freq == "Q" else 12
        base_start, base_end = (
            window.baseline_start.asfreq(freq),
            window.baseline_end.asfreq(freq),
        )

        def compare(new, old):
            if old is None or pd.isna(old):
                return None
            return new - old if ind.compare_as == "points" else 100 * (new / old - 1)

        year_ago = data.get(latest_p - per_year)
        base_periods = pd.period_range(base_start, base_end, freq=freq)
        if ind.seasonal in SEASONAL_SAME_MONTH:
            base_p = next((p for p in base_periods if p.month == latest_p.month), None)
            base = data.get(base_p) if base_p is not None else None
        else:
            base_window = data.reindex(base_periods)
            base = base_window.mean() if base_window.notna().any() else None
        note = None
        if ind.target is not None:
            note = f"{latest - ind.target:+.1f} points against the {ind.target:g}% target"
        return schemas.ContextItem(
            id=ind.id,
            name=ind.name,
            role=ind.role,
            unit=ind.unit,
            compare_as=ind.compare_as,
            why=ind.why,
            source_url=ind.source_url,
            latest_period=_fmt(latest_p),
            latest_value=latest,
            change_vs_year_ago=_num(compare(latest, year_ago)),
            change_vs_baseline=_num(compare(latest, base)),
            target=ind.target,
            note=note,
            freshness=self._freshness(ind.id, latest_p, ind.frequency, ind.typical_lag_days),
            series=_points(data[data.index >= base_start]),
        )

    def context(self, window: Window) -> list[schemas.ContextItem]:
        roles = self.registry.by_role("risk") + self.registry.by_role("tourism_detail")
        return [self._context_item(i, window) for i in roles]

    # ------------------------------------------------------------ pulse and status

    def pulse(self) -> schemas.PulseOut:
        w = self.registry.weather
        frame = electricity_pulse(
            self.store.load("electricity_demand_daily"),
            self.store.load("weather_temperature_daily"),
            self._inputs().weather_model,
            w.heating_base_c,
            w.cooling_base_c,
        )
        if frame.empty:
            return schemas.PulseOut(
                window_days=WINDOW_DAYS,
                latest_date=None,
                adjusted_change=None,
                raw_change=None,
                demand_to=None,
                note="Collecting daily history: the pulse needs just over a year of daily data.",
                series=[],
            )
        frame = frame[frame.index > frame.index.max() - pd.Timedelta(days=365)]
        # Temperatures arrive a few days after demand, so the headline figure is the last day
        # with both; demand alone may run a few days further.
        adjusted = frame["adjusted"].dropna()
        latest = adjusted.index[-1] if not adjusted.empty else frame.index[-1]
        last = frame.loc[latest]
        return schemas.PulseOut(
            window_days=WINDOW_DAYS,
            latest_date=_fmt(latest),
            adjusted_change=_num(last["adjusted"]),
            raw_change=_num(last["raw"]),
            demand_to=_fmt(frame.index[-1]),
            note=(
                f"Electricity demand over the last {WINDOW_DAYS} days against the same "
                f"{WINDOW_DAYS} days a year earlier, adjusted for weather. Above zero means "
                "demand is running ahead of last year."
            ),
            series=[
                schemas.PulsePoint(
                    date=_fmt(d), raw=_num(row["raw"]), adjusted=_num(row["adjusted"])
                )
                for d, row in frame.iterrows()
            ],
        )

    def _stored_freshness(self, series_id: str, frequency: str, lag_days: int) -> schemas.Freshness:
        """Freshness of a series shown as stored (context panels and GDP)."""
        data = self.store.load(series_id)
        latest = data.index[-1] if not data.empty else None
        return self._freshness(series_id, latest, frequency, lag_days)

    def status(self) -> schemas.StatusOut:
        sources = [
            schemas.SourceStatus(
                id=i.id,
                name=i.name,
                source=i.source.type,
                freshness=self._indicator_freshness(i)
                if i.role in ("index", "sentiment")
                else self._stored_freshness(i.id, i.frequency, i.typical_lag_days),
            )
            for i in self.registry.indicators
        ]
        temps = self.store.load("weather_temperature_daily")
        sources.append(
            schemas.SourceStatus(
                id="weather",
                name="Temperature (7 cities)",
                source="openmeteo",
                freshness=self._freshness(  # fetches are logged under "weather"
                    "weather",
                    temps.index[-1] if not temps.empty else None,
                    "daily",
                    WEATHER_LAG_DAYS,
                ),
            )
        )
        return schemas.StatusOut(
            refreshing=self.refreshing, last_refresh=self.last_refresh, sources=sources
        )

    # ------------------------------------------------------------ refresh

    def refresh(self) -> list[Outcome]:
        """Fetch the latest data. Returns [] if a refresh is already running."""
        if not self._lock.acquire(blocking=False):
            return []
        try:
            self.refreshing = True
            client = self.client_factory() if self.client_factory else None
            outcomes = refresh_all(self.registry, self.store, client)
            self._version += 1
            self._cache.clear()  # free the results computed on the old data
            self.last_refresh = datetime.now(UTC).isoformat(timespec="seconds")
            return outcomes
        finally:
            self.refreshing = False
            self._lock.release()

    def refresh_in_background(self) -> bool:
        if self.refreshing:
            return False
        threading.Thread(target=self.refresh, daemon=True).start()
        return True
