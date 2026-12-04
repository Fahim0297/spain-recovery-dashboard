"""Weight test and shock comparison: checked on the bundled snapshot data."""

import numpy as np
import pytest

from app.config import load_registry
from app.robustness import shock_path, weight_grid, weight_sensitivity
from app.service import DashboardService
from app.store import Store


@pytest.fixture(scope="module")
def service(tmp_path_factory):
    store = Store(tmp_path_factory.mktemp("robust") / "robust.sqlite")
    store.seed_from_snapshot()
    return DashboardService(load_registry(), store)


def test_weight_grid_covers_every_allowed_weighting():
    grid = weight_grid(4, 0.10, 0.40, 0.05)
    assert grid.shape == (231, 4)
    assert np.allclose(grid.sum(axis=1), 1)
    assert grid.min() >= 0.10 - 1e-12 and grid.max() <= 0.40 + 1e-12
    assert len({tuple(row) for row in grid}) == len(grid)  # no duplicates
    assert [0.25, 0.25, 0.25, 0.25] in grid.tolist()  # equal weights are one of them
    assert len(weight_grid(4, 0.0, 1.0, 0.05)) == 1771  # any weights, for the GDP fit


def test_weight_test_brackets_the_index_and_matches_the_gdp_check(service):
    result = service._result(service.window())
    s = weight_sensitivity(result, service.registry)
    assert s.weightings == 231
    assert (s.low <= s.equal + 1e-9).all() and (s.equal <= s.high + 1e-9).all()
    equal, *without, best = s.schemes
    assert equal.kind == "equal" and best.kind == "best_fit"
    assert equal.correlation == pytest.approx(result.validation.correlation)
    assert best.correlation >= equal.correlation - 1e-9  # tuning can only match or beat it
    # Leaving a category out = the average of the other three
    groups = result.index.groups.reindex(result.index.index.index)
    first = groups.columns[0]
    assert without[0].index.iloc[-1] == pytest.approx(groups.drop(columns=first).iloc[-1].mean())
    assert without[0].weights[first] == 0


def test_no_gdp_fit_when_gdp_never_fell(service):
    s = weight_sensitivity(service._result(service.window("energy_2022")), service.registry)
    assert all(sc.kind != "best_fit" for sc in s.schemes)
    assert all(sc.correlation is None for sc in s.schemes)


def test_shock_paths_line_up_on_the_shock_month(service):
    covid = shock_path(service._result(service.window()))
    assert covid.path.index[0] == 0
    assert covid.path.iloc[covid.path.to_numpy().argmin()] < 5  # the low, near zero
    assert 60 < covid.readings[12] < 85
    assert covid.gdp_fell_below and covid.gdp_quarters_back == 9  # baseline: 2019, not Q1 2020
    energy = shock_path(service._result(service.window("energy_2022")))
    assert energy.indicators_fell == 3 and not energy.gdp_fell_below  # GDP kept growing
    assert energy.readings[60] is None  # not five years of data yet
