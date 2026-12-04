"""Robustness checks on the Recovery Index.

Two questions a reviewer will ask:

1. Do the category weights matter? The index weights four categories equally. The weight test
   recomputes it under every weighting in a fixed grid (each category 10-40% by default, in 5%
   steps) and reports the range, the index with each category left out, and the weights that
   would track GDP best.
2. How does this shock compare with others? Each shock's index is lined up by months since
   the shock, with readings after one, two and five years and when GDP got back to its
   pre-shock level.

Both reuse results the engine has already computed; nothing here changes the index itself.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .config import Registry
from .recovery import RecoveryResult, Validation, Window

READINGS_MONTHS = (12, 24, 60)  # comparison readings: after one, two and five years


# ---------------------------------------------------------------- weight test


def weight_grid(n: int, low: float, high: float, step: float) -> np.ndarray:
    """Every weighting of n categories with each weight in [low, high], in `step` increments,
    summing to 1. Worked in whole steps so 0.1 + 0.2 rounding never drops a weighting.
    Returns an array of shape (weightings, n)."""
    units = round(1 / step)
    lo, hi = round(low / step), round(high / step)
    rows = [w for w in itertools.product(range(lo, hi + 1), repeat=n) if sum(w) == units]
    return np.array(rows, dtype=float).reshape(-1, n) / units


@dataclass
class Scheme:
    label: str
    kind: str  # "equal", "without" or "best_fit"
    weights: dict[str, float]
    index: pd.Series
    correlation: float | None


@dataclass
class Sensitivity:
    weightings: int
    low: pd.Series  # lowest index across the grid, month by month
    high: pd.Series  # highest
    equal: pd.Series
    schemes: list[Scheme]


def _gdp_comparison(
    groups: pd.DataFrame, validation: Validation | None, window: Window, quarters: int
) -> tuple[pd.DataFrame, pd.Series] | None:
    """Quarterly averages of each category and the GDP scores over the same quarters, as used by
    the GDP check. None when GDP never really fell or there are too few quarters."""
    if validation is None or not validation.gdp_fell:
        return None
    by_quarter = groups.groupby(groups.index.asfreq("Q")).mean()
    both = by_quarter.join(validation.gdp_scores.rename("_gdp"), how="inner").dropna()
    both = both[both.index < window.in_freq("Q").shock + quarters]
    if len(both) < 4 or both["_gdp"].std() == 0:
        return None
    return both.drop(columns="_gdp"), both["_gdp"]


def _correlations(areas_q: pd.DataFrame, gdp: pd.Series, weights: np.ndarray) -> np.ndarray:
    """Correlation with GDP for many weightings at once. A weighted average of quarterly
    averages equals the quarterly average of the weighted index, so this matches the GDP
    check exactly."""
    x = areas_q.to_numpy() @ weights.T  # quarters x weightings
    x = x - x.mean(axis=0)
    g = (gdp.to_numpy() - gdp.mean())[:, None]
    denom = np.sqrt((x**2).sum(axis=0) * (g**2).sum())
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(denom > 0, (x * g).sum(axis=0) / denom, np.nan)


def weight_sensitivity(result: RecoveryResult, registry: Registry) -> Sensitivity | None:
    """Recompute the index under other category weights for the chosen shock."""
    index = result.index.index
    groups = result.index.groups.reindex(index.index)
    if index.empty or groups.empty:
        return None
    names = list(groups.columns)
    base = np.array([registry.groups[g].weight for g in names])
    base = base / base.sum()
    settings = registry.sensitivity
    grid = weight_grid(len(names), settings.min_weight, settings.max_weight, settings.step)
    if not len(grid):
        return None

    values = groups.to_numpy()
    paths = values @ grid.T  # months x weightings
    low = pd.Series(paths.min(axis=1), index=index.index)
    high = pd.Series(paths.max(axis=1), index=index.index)

    comparison = _gdp_comparison(
        groups, result.validation, result.window, registry.index.validation_quarters
    )

    def corr(weights: np.ndarray) -> float | None:
        if comparison is None:
            return None
        value = _correlations(*comparison, weights[None, :])[0]
        return None if np.isnan(value) else float(value)

    def scheme(label: str, kind: str, weights: np.ndarray) -> Scheme:
        return Scheme(
            label=label,
            kind=kind,
            weights={g: float(round(w, 4)) for g, w in zip(names, weights, strict=True)},
            index=pd.Series(values @ weights, index=index.index),
            correlation=corr(weights),
        )

    schemes = [scheme("Equal weights", "equal", base)]
    for i, g in enumerate(names):
        without = base.copy()
        without[i] = 0
        schemes.append(
            scheme(f"Without {registry.groups[g].name}", "without", without / without.sum())
        )
    if comparison is not None:
        # Any weights at all (0-100%), to show the most that tuning could gain
        free = weight_grid(len(names), 0.0, 1.0, settings.step)
        fits = _correlations(*comparison, free)
        if np.isfinite(fits).any():
            schemes.append(
                scheme("Weights that track GDP best", "best_fit", free[np.nanargmax(fits)])
            )
    return Sensitivity(len(grid), low, high, index, schemes)


# ---------------------------------------------------------------- shock comparison


@dataclass
class ShockPath:
    window: Window
    path: pd.Series  # the index by months since the shock (0 = the shock month)
    readings: dict[int, float | None]
    indicators_fell: int
    indicators_scored: int
    gdp_quarters_back: int | None  # quarters until GDP regained its pre-shock level
    gdp_fell_below: bool  # GDP dipped below its pre-shock level at all


def shock_path(result: RecoveryResult) -> ShockPath:
    """One shock's recovery, lined up by months since the shock."""
    window = result.window
    index = result.index.index
    months = [(p - window.shock).n for p in index.index]
    path = pd.Series(index.to_numpy(), index=months)
    readings = {m: (float(path[m]) if m in path.index else None) for m in READINGS_MONTHS}

    scored = [r for r in result.indicators.values() if r.indicator.role == "index" and r.available]

    back, below = None, False
    v = result.validation
    if v is not None:
        change = v.gdp_change.dropna()
        dips = change[change < 0]
        below = not dips.empty
        if below:
            recovered = change[(change.index > dips.index[0]) & (change >= 0)]
            if not recovered.empty:
                back = (recovered.index[0] - window.in_freq("Q").shock).n
    return ShockPath(
        window=window,
        path=path,
        readings=readings,
        indicators_fell=sum(r.fell for r in scored),
        indicators_scored=len(scored),
        gdp_quarters_back=back,
        gdp_fell_below=below,
    )
