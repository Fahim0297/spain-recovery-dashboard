import copy

import pytest
import yaml
from pydantic import ValidationError

from app.config import REGISTRY_PATH, load_registry, parse_registry


@pytest.fixture
def raw():
    with open(REGISTRY_PATH, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def test_registry_loads_with_expected_roles():
    reg = load_registry()
    assert len(reg.by_role("index")) == 7
    assert len(reg.by_role("sentiment")) == 2
    assert {i.id for i in reg.by_role("risk")} == {"inflation", "bond_spread"}
    assert [i.id for i in reg.by_role("validation")] == ["gdp"]


def test_every_group_has_index_indicators_and_weights_sum_to_one():
    reg = load_registry()
    for key in reg.groups:
        assert any(i.group == key for i in reg.by_role("index"))
    assert sum(g.weight for g in reg.groups.values()) == pytest.approx(1.0)


def test_default_shock_is_covid():
    key, preset = load_registry().default_shock
    assert key == "covid_2020" and preset.shock == "2020-03"


def test_duplicate_ids_rejected(raw):
    bad = copy.deepcopy(raw)
    bad["indicators"].append(copy.deepcopy(bad["indicators"][0]))
    with pytest.raises(ValidationError, match="unique"):
        parse_registry(bad)


def test_baseline_must_end_before_shock(raw):
    bad = copy.deepcopy(raw)
    bad["shocks"]["covid_2020"]["baseline"] = ["2019-06", "2020-05"]
    with pytest.raises(ValidationError, match="baseline must end before"):
        parse_registry(bad)


def test_index_indicator_without_group_rejected(raw):
    bad = copy.deepcopy(raw)
    bad["indicators"][0].pop("group")
    with pytest.raises(ValidationError, match="must belong to a group"):
        parse_registry(bad)


def test_unknown_source_type_rejected(raw):
    bad = copy.deepcopy(raw)
    bad["indicators"][0]["source"] = {"type": "made_up"}
    with pytest.raises(ValidationError):
        parse_registry(bad)


def test_weight_test_settings_are_checked():
    from pydantic import ValidationError

    from app.config import SensitivitySettings

    assert SensitivitySettings().min_weight == 0.10
    with pytest.raises(ValidationError):
        SensitivitySettings(min_weight=0.4, max_weight=0.1)
    with pytest.raises(ValidationError):
        SensitivitySettings(min_weight=0.12, max_weight=0.4, step=0.05)  # not a whole step
