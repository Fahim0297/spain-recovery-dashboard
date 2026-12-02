"""Cache behaviour and the fallback to last good data when a source fails."""

import json
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from app.config import load_registry
from app.connectors.base import SourceError
from app.refresh import refresh_all
from app.store import Store

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "test.sqlite")


def test_roundtrip_monthly_quarterly_daily(store):
    m = pd.Series([1.0, 2.0], index=pd.period_range("2024-01", periods=2, freq="M"))
    q = pd.Series([3.0], index=pd.period_range("2024Q1", periods=1, freq="Q"))
    d = pd.Series([4.0, 5.0], index=pd.date_range("2024-01-01", periods=2, freq="D"))
    store.save("m", m, "monthly")
    store.save("q", q, "quarterly")
    store.save("d", d, "daily")
    pd.testing.assert_series_equal(store.load("m"), m, check_freq=False)
    assert store.load("q").index[0] == pd.Period("2024Q1", "Q")
    assert list(store.load("d").values) == [4.0, 5.0]


def test_replace_versus_upsert(store):
    idx = pd.period_range("2024-01", periods=3, freq="M")
    store.save("s", pd.Series([1.0, 2.0, 3.0], index=idx), "monthly")
    store.save("s", pd.Series([9.0], index=idx[-1:]), "monthly", replace=False)
    assert list(store.load("s").values) == [1.0, 2.0, 9.0]
    store.save("s", pd.Series([7.0], index=idx[:1]), "monthly")  # replace
    assert list(store.load("s").values) == [7.0]


def test_snapshot_export_and_seed(store, tmp_path):
    store.save(
        "m", pd.Series([1.5], index=pd.period_range("2024-01", periods=1, freq="M")), "monthly"
    )
    store.export_snapshot(tmp_path / "snap")
    fresh = Store(tmp_path / "fresh.sqlite")
    assert fresh.seed_from_snapshot(tmp_path / "snap") == 1
    assert fresh.load("m").iloc[0] == 1.5
    assert fresh.fetch_status("m")["last_success"] is not None


class FakeClient:
    """Serves saved fixtures; every source except Eurostat can be made to fail."""

    def __init__(self, failing: bool):
        self.failing = failing

    def get_json(self, url, params=None):
        if "eurostat" in url:
            name = "eurostat_namq_10_gdp.json" if "namq" in url else "eurostat_une_rt_m.json"
            return json.loads((FIXTURES / name).read_text())
        if self.failing:
            raise SourceError("source unavailable")
        if "ine.es" in url:
            return json.loads((FIXTURES / "ine_EOT25.json").read_text())
        if "ree.es" in url:
            return json.loads((FIXTURES / "ree_daily.json").read_text())
        if "open-meteo" in url:
            return json.loads((FIXTURES / "openmeteo_madrid.json").read_text())
        raise AssertionError(url)

    def get_text(self, url, params=None):
        if self.failing:
            raise SourceError("source unavailable")
        return (FIXTURES / "ecb_irs_es.csv").read_text()


def test_failed_source_keeps_last_good_data(store):
    registry = load_registry()
    previous = pd.Series([42.0], index=pd.period_range("2026-01", periods=1, freq="M"))
    store.save("hotel_nights", previous, "monthly")

    outcomes = {
        o.series_id: o
        for o in refresh_all(registry, store, FakeClient(failing=True), today=date(2026, 4, 3))
    }
    assert outcomes["unemployment_rate"].ok  # Eurostat still works
    assert not outcomes["hotel_nights"].ok
    assert store.load("hotel_nights").iloc[0] == 42.0  # untouched
    status = store.fetch_status("hotel_nights")
    assert status["last_attempt_ok"] is False and "unavailable" in status["last_error"]


def test_successful_refresh_stores_every_source(store):
    registry = load_registry()
    outcomes = refresh_all(registry, store, FakeClient(failing=False), today=date(2026, 4, 3))
    failed = [o.series_id for o in outcomes if not o.ok]
    # The daily fixtures are short, so weather history cannot produce a complete month.
    assert set(failed) <= {"weather", "electricity_demand"}
    assert not store.load("hotel_nights").empty
    assert not store.load("bond_spread").empty
