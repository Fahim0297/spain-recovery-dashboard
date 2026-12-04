"""Shapes of the API responses. FastAPI uses these to validate output and to document
every endpoint at /docs."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class Point(BaseModel):
    period: str = Field(description="YYYY-MM, YYYYQn or YYYY-MM-DD")
    value: float | None


class WindowOut(BaseModel):
    key: str
    label: str
    shock: str
    baseline_start: str
    baseline_end: str


class ShockPresetOut(BaseModel):
    key: str
    label: str
    shock: str
    baseline: tuple[str, str]
    default: bool


class Momentum(BaseModel):
    months: int
    change: float = Field(description="Change in the index over the period, in points")
    direction: Literal["up", "down", "flat"]


class Headline(BaseModel):
    value: float
    period: str
    worst_value: float
    worst_period: str
    momentum: Momentum | None
    indicators_used: int
    indicators_total: int
    indicators_scored: int = Field(description="Hard-data indicators that could be scored")
    indicators_fell: int = Field(
        description="Scored indicators that fell further than twice their normal year-to-year "
        "swing after the shock"
    )
    steady: bool = Field(
        description="No real fall to recover from: no indicator left its normal range, or the "
        "index never dropped below 90"
    )


class Freshness(BaseModel):
    latest_period: str | None
    next_expected: str | None = Field(description="When the next release should be out")
    last_success: str | None
    last_attempt_ok: bool | None
    last_error: str | None
    status: Literal["ok", "late", "stale", "missing"] = Field(
        description="ok; late = a newer release should exist; stale = last fetch failed, "
        "showing cached data; missing = no data"
    )


class IndicatorSummary(BaseModel):
    id: str
    name: str
    role: str
    group: str | None
    unit: str
    compare_as: str
    higher_is_better: bool
    why: str
    source_url: str
    available: bool
    reason: str | None = Field(description="Why the indicator cannot be scored for this shock")
    latest_period: str | None
    latest_value: float | None
    latest_score: float | None
    change_vs_baseline: float | None
    fell_beyond_normal: bool | None = Field(
        description="Fell further than twice its normal swing after the shock"
    )
    freshness: Freshness


class GroupOut(BaseModel):
    id: str
    name: str
    weight: float
    latest: float | None
    series: list[Point]


class SignalOut(BaseModel):
    value: float | None
    period: str | None
    series: list[Point]


class ValidationOut(BaseModel):
    correlation: float | None
    strength: str | None = Field(description="strong, moderate or weak; None without a correlation")
    quarters: int
    gdp: list[Point]
    index: list[Point]
    note: str
    gdp_fell: bool = Field(description="GDP fell further than twice its normal swing")
    gdp_change: float | None = Field(description="Latest GDP, % against its pre-shock level")
    gdp_period: str | None = Field(description="Quarter of the latest GDP figure")


class HardestHitOut(BaseModel):
    id: str
    name: str
    role: str
    unit: str
    compare_as: str
    higher_is_better: bool
    why: str
    left_normal_range: bool = Field(
        description="Moved further than its normal range; False means it is only the closest"
    )
    times_normal_range: float = Field(description="Worst move, in multiples of the normal range")
    worst_period: str
    worst_change: float | None = Field(description="Change against the pre-shock level at worst")
    latest_period: str | None
    latest_change: float | None
    normal_range: float | None = Field(description="Half-width of the normal range")
    series: list[Point] = Field(description="Change against the pre-shock level")


class RecoveryOut(BaseModel):
    window: WindowOut
    headline: Headline | None
    index: list[Point]
    groups: list[GroupOut]
    sentiment: SignalOut
    validation: ValidationOut | None
    hardest_hit: HardestHitOut | None
    indicators: list[IndicatorSummary]
    weather_note: str


class IndicatorPoint(BaseModel):
    period: str
    value: float | None = Field(description="As used by the index (electricity: weather-adjusted)")
    raw: float | None = Field(description="As published by the source")
    score: float | None
    change_vs_baseline: float | None


class IndicatorDetail(BaseModel):
    summary: IndicatorSummary
    baseline: float | None
    normal_swing: float | None
    normal_range: float | None = Field(
        description="Half-width of the normal range (2x the normal swing), in the same units as "
        "change_vs_baseline"
    )
    series: list[IndicatorPoint]


class ContextItem(BaseModel):
    id: str
    name: str
    role: str
    unit: str
    compare_as: str
    why: str
    source_url: str
    latest_period: str | None
    latest_value: float | None
    change_vs_year_ago: float | None
    change_vs_baseline: float | None = Field(description="Against the same month of the baseline")
    target: float | None
    note: str | None
    freshness: Freshness
    series: list[Point]


class PulsePoint(BaseModel):
    date: str
    raw: float | None
    adjusted: float | None


class PulseOut(BaseModel):
    window_days: int
    latest_date: str | None = Field(
        description="Last day with a weather-adjusted figure (temperatures arrive a few days "
        "after demand)"
    )
    adjusted_change: float | None
    raw_change: float | None
    demand_to: str | None = Field(description="Last day of demand data")
    note: str
    series: list[PulsePoint]


class SourceStatus(BaseModel):
    id: str
    name: str
    source: str
    freshness: Freshness


class StatusOut(BaseModel):
    refreshing: bool
    last_refresh: str | None
    sources: list[SourceStatus]


class RefreshOut(BaseModel):
    started: bool
    message: str


# ---------------------------------------------------------------- robustness


class CustomRangeOut(BaseModel):
    earliest: str = Field(description="Earliest month a custom shock can start")
    latest: str = Field(description="Latest month with index data; later months have no data yet")


class MonthPoint(BaseModel):
    month: int = Field(description="Months since the shock (0 = the shock month)")
    value: float | None


class ShockPathOut(BaseModel):
    key: str
    label: str
    shock: str
    preset: bool
    default: bool = Field(description="The preset the dashboard opens on")
    steady: bool = Field(description="No real fall: same rule as the headline")
    indicators_fell: int
    indicators_scored: int
    path: list[MonthPoint]
    after_1y: float | None
    after_2y: float | None
    after_5y: float | None
    latest: float | None
    latest_period: str | None
    gdp_quarters_back: int | None = Field(
        description="Quarters until real GDP regained its pre-shock level (None: not yet, or "
        "it never fell below)"
    )
    gdp_fell_below: bool
    gdp_correlation: float | None = Field(description="The GDP check's correlation")
    gdp_agreement: str = Field(description="Strong, Moderate, Weak, or why there is no match")


class CompareOut(BaseModel):
    shocks: list[ShockPathOut]


class WeightSchemeOut(BaseModel):
    label: str
    kind: str = Field(description="equal, without (one category left out) or best_fit")
    weights: dict[str, float]
    latest: float | None
    correlation: float | None = Field(description="Correlation with GDP, as in the GDP check")


class BandPoint(BaseModel):
    period: str
    low: float
    high: float
    equal: float


class SensitivityOut(BaseModel):
    weightings: int = Field(description="Number of weightings tried")
    min_weight: float
    max_weight: float
    step: float
    latest_period: str | None
    latest_low: float | None
    latest_high: float | None
    latest_equal: float | None
    band: list[BandPoint]
    schemes: list[WeightSchemeOut]
