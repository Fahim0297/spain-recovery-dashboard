"""Load and validate the indicator registry (indicators.yaml).

Validation runs at startup, so a typo in the YAML fails loudly instead of
silently producing a wrong index.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator

REGISTRY_PATH = Path(__file__).with_name("indicators.yaml")

Role = Literal["index", "sentiment", "risk", "tourism_detail", "validation"]
Frequency = Literal["daily", "monthly", "quarterly"]
Seasonal = Literal["published_adjusted", "same_month_baseline", "weather_adjusted"]


# ---------- data sources ----------


class EurostatSource(BaseModel):
    type: Literal["eurostat"]
    dataset: str
    filters: dict[str, str]


class IneSource(BaseModel):
    type: Literal["ine"]
    series: str


class ReeSource(BaseModel):
    type: Literal["ree"]
    endpoint: str


class EcbSource(BaseModel):
    type: Literal["ecb"]
    dataset: str
    series: dict[Literal["minuend", "subtrahend"], str]
    scale: float = 1.0


Source = Annotated[EurostatSource | IneSource | ReeSource | EcbSource, Field(discriminator="type")]


# ---------- registry pieces ----------


class Indicator(BaseModel):
    id: str
    name: str
    role: Role
    group: str | None = None
    source: Source
    frequency: Frequency
    unit: str
    higher_is_better: bool
    compare_as: Literal["percent", "points"] = "percent"
    seasonal: Seasonal
    typical_lag_days: int = Field(ge=0)
    target: float | None = None
    why: str
    source_url: str

    @model_validator(mode="after")
    def index_needs_group(self) -> Indicator:
        if self.role == "index" and not self.group:
            raise ValueError(f"index indicator '{self.id}' must belong to a group")
        return self


class Group(BaseModel):
    name: str
    weight: float = Field(gt=0, le=1)


class IndexSettings(BaseModel):
    baseline_months: int = Field(ge=6)
    calm_window_months: int = Field(ge=12)
    floor_multiplier: float = Field(gt=0)
    score_cap: float = Field(ge=100)
    carry_forward_months: int = Field(ge=0)
    validation_quarters: int = Field(default=16, ge=4)


class SensitivitySettings(BaseModel):
    """Range of category weights tried in the weight test."""

    min_weight: float = Field(default=0.10, ge=0, lt=1)
    max_weight: float = Field(default=0.40, gt=0, le=1)
    step: float = Field(default=0.05, gt=0, le=0.5)

    @model_validator(mode="after")
    def sensible(self) -> SensitivitySettings:
        if self.min_weight >= self.max_weight:
            raise ValueError("min_weight must be below max_weight")
        for name in ("min_weight", "max_weight"):
            units = getattr(self, name) / self.step
            if abs(units - round(units)) > 1e-9:
                raise ValueError(f"{name} must be a multiple of step")
        return self


class ShockPreset(BaseModel):
    label: str
    shock: str  # "YYYY-MM"
    baseline: tuple[str, str]
    default: bool = False

    @field_validator("shock")
    @classmethod
    def month_format(cls, v: str) -> str:
        _parse_month(v)
        return v

    @model_validator(mode="after")
    def baseline_before_shock(self) -> ShockPreset:
        start, end = (_parse_month(m) for m in self.baseline)
        if not start <= end < _parse_month(self.shock):
            raise ValueError(f"shock '{self.label}': baseline must end before the shock month")
        return self


class City(BaseModel):
    name: str
    lat: float
    lon: float
    weight: float = Field(gt=0)


class WeatherSettings(BaseModel):
    heating_base_c: float
    cooling_base_c: float
    cities: list[City] = Field(min_length=1)


class Country(BaseModel):
    code: str
    name: str


class Registry(BaseModel):
    country: Country
    groups: dict[str, Group]
    index: IndexSettings
    sensitivity: SensitivitySettings = SensitivitySettings()
    shocks: dict[str, ShockPreset]
    weather: WeatherSettings
    indicators: list[Indicator]

    @model_validator(mode="after")
    def consistent(self) -> Registry:
        ids = [i.id for i in self.indicators]
        if len(ids) != len(set(ids)):
            raise ValueError("indicator ids must be unique")
        for ind in self.indicators:
            if ind.group and ind.group not in self.groups:
                raise ValueError(f"indicator '{ind.id}' uses unknown group '{ind.group}'")
        index_groups = {i.group for i in self.indicators if i.role == "index"}
        missing = set(self.groups) - index_groups
        if missing:
            raise ValueError(f"groups with no index indicator: {sorted(missing)}")
        if abs(sum(g.weight for g in self.groups.values()) - 1) > 1e-9:
            raise ValueError("group weights must sum to 1")
        if sum(s.default for s in self.shocks.values()) != 1:
            raise ValueError("exactly one shock preset must be marked default")
        return self

    # convenience lookups
    def by_role(self, role: Role) -> list[Indicator]:
        return [i for i in self.indicators if i.role == role]

    def get(self, indicator_id: str) -> Indicator:
        for ind in self.indicators:
            if ind.id == indicator_id:
                return ind
        raise KeyError(indicator_id)

    @property
    def default_shock(self) -> tuple[str, ShockPreset]:
        return next((k, s) for k, s in self.shocks.items() if s.default)

    def shocks_newest_first(self) -> list[tuple[str, ShockPreset]]:
        """Presets in the order the dashboard lists them, whatever order the file uses."""
        return sorted(self.shocks.items(), key=lambda item: item[1].shock, reverse=True)


def _parse_month(value: str) -> tuple[int, int]:
    try:
        year, month = value.split("-")
        y, m = int(year), int(month)
    except ValueError as exc:
        raise ValueError(f"'{value}' is not a YYYY-MM month") from exc
    if not 1 <= m <= 12:
        raise ValueError(f"'{value}' is not a YYYY-MM month")
    return y, m


def parse_registry(data: dict) -> Registry:
    return Registry.model_validate(data)


@lru_cache
def load_registry(path: Path = REGISTRY_PATH) -> Registry:
    with open(path, encoding="utf-8") as fh:
        return parse_registry(yaml.safe_load(fh))
