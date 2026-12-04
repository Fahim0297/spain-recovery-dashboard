"""API endpoints, served from the bundled snapshot (no network)."""

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.config import load_registry
from app.main import create_app
from app.pulse import electricity_pulse
from app.service import DashboardService
from app.store import Store
from app.weather import WeatherModel


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    store = Store(tmp_path_factory.mktemp("api") / "api.sqlite")
    store.seed_from_snapshot()
    service = DashboardService(load_registry(), store)
    return TestClient(create_app(service, scheduler=False))


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_registry_lists_all_indicators(client):
    body = client.get("/api/registry").json()
    assert body["country"]["code"] == "ES"
    assert len(body["indicators"]) == 14


def test_shock_presets(client):
    keys = {s["key"] for s in client.get("/api/shocks").json()}
    assert keys == {"covid_2020", "energy_2022", "euro_2012", "gfc_2008"}


def test_recovery_default_is_covid(client):
    body = client.get("/api/recovery").json()
    assert body["window"]["key"] == "covid_2020"
    h = body["headline"]
    assert 0 <= h["value"] <= 110 and h["worst_period"] == "2020-04"
    assert h["indicators_total"] == 7
    assert len(body["groups"]) == 4
    assert body["validation"]["correlation"] > 0.9
    assert {i["role"] for i in body["indicators"]} == {"index", "sentiment"}
    assert all(
        i["freshness"]["status"] in {"ok", "late", "stale", "missing"} for i in body["indicators"]
    )


def test_recovery_for_older_shock_explains_missing_indicators(client):
    body = client.get("/api/recovery", params={"shock": "gfc_2008"}).json()
    missing = {i["id"]: i["reason"] for i in body["indicators"] if not i["available"]}
    assert "business_registrations" in missing and "baseline" in missing["business_registrations"]


def test_headline_counts_real_falls(client):
    covid = client.get("/api/recovery").json()["headline"]
    assert covid["indicators_fell"] == covid["indicators_scored"] == 7
    assert covid["steady"] is False
    # 2022: with Covid kept out of the normal-swing window, exports, electricity and new
    # businesses did fall beyond their normal ranges; the index dipped, then recovered
    energy = client.get("/api/recovery", params={"shock": "energy_2022"}).json()
    assert energy["headline"]["indicators_fell"] == 3
    assert energy["headline"]["steady"] is False
    assert "never fell" in energy["validation"]["note"]  # GDP kept growing
    # Apr 2025: one indicator edged past its range, but the index never dipped: held steady
    quiet = client.get("/api/recovery", params={"custom": "2025-04"}).json()["headline"]
    assert quiet["indicators_fell"] == 1 and quiet["worst_value"] > 90
    assert quiet["steady"] is True


def test_gdp_note_explains_a_weak_match(client):
    covid = client.get("/api/recovery").json()["validation"]
    assert covid["strength"] == "strong" and "correlation\u00a00.99" in covid["note"]
    # 2008: GDP fell, flattened, then fell again within the 16 quarters compared
    gfc = client.get("/api/recovery", params={"shock": "gfc_2008"}).json()["validation"]
    assert gfc["strength"] == "weak"
    assert "barely started to recover" in gfc["note"] and "never rose above 10" in gfc["note"]
    assert "index climbed to 43" in gfc["note"]


def test_custom_shock(client):
    body = client.get("/api/recovery", params={"custom": "2024-10"}).json()
    assert body["window"]["key"] == "custom" and body["window"]["baseline_end"] == "2024-09"


@pytest.mark.parametrize(
    "params,code",
    [({"shock": "nope"}, 404), ({"custom": "2024-13"}, 422), ({"custom": "1999-01"}, 422)],
)
def test_bad_shock_parameters(client, params, code):
    assert client.get("/api/recovery", params=params).status_code == code


def test_indicator_detail(client):
    body = client.get("/api/indicators/electricity_demand").json()
    assert body["summary"]["id"] == "electricity_demand"
    assert body["baseline"] == pytest.approx(100)  # seasonal: % of the same baseline month
    assert 0 < body["normal_range"] < 20  # % band around the pre-shock level
    point = body["series"][-1]
    assert point["raw"] is not None and point["value"] is not None  # raw vs weather-adjusted


def test_unknown_indicator(client):
    assert client.get("/api/indicators/nope").status_code == 404


def test_context_panels(client):
    items = {i["id"]: i for i in client.get("/api/context").json()}
    assert set(items) == {"inflation", "bond_spread", "tourist_arrivals", "tourist_spending"}
    assert items["inflation"]["target"] == 2.0 and "target" in items["inflation"]["note"]


def test_status_covers_every_source(client):
    body = client.get("/api/status").json()
    assert len(body["sources"]) == 15  # 14 indicators + weather


def test_pulse_shape(client):
    body = client.get("/api/pulse").json()
    assert body["window_days"] == 28 and "note" in body


def test_pulse_headline_uses_last_day_with_weather(tmp_path):
    """Temperatures arrive days after demand: the headline must not be a blank."""
    from app.config import load_registry
    from app.service import DashboardService
    from app.store import Store

    store = Store(tmp_path / "pulse.sqlite")
    store.seed_from_snapshot()
    temps = store.load("weather_temperature_daily")
    store.save("weather_temperature_daily", temps.iloc[:-5], "daily", replace=True)  # 5 days behind
    body = DashboardService(load_registry(), store).pulse()
    assert body.adjusted_change is not None
    assert body.latest_date < body.demand_to or body.latest_date == body.demand_to


def test_hardest_hit_per_shock(client):
    def hit(**params):
        return client.get("/api/recovery", params=params).json()["hardest_hit"]

    covid = hit()
    assert covid["id"] == "retail_volume" and covid["worst_period"] == "2020-04"
    assert covid["left_normal_range"] and covid["worst_change"] < -25
    assert hit(shock="gfc_2008")["id"] == "unemployment_rate"
    assert hit(shock="energy_2022")["id"] == "electricity_demand"
    assert hit(shock="euro_2012")["id"] == "unemployment_rate"  # not Covid, eight years later
    # No core indicator left its range, so the risk that did shows: inflation
    jan26 = hit(custom="2026-01")
    assert jan26["id"] == "inflation" and jan26["role"] == "risk" and jan26["left_normal_range"]
    assert hit(custom="2016-01")["worst_period"] == "2020-04"  # agrees with the headline's low
    assert hit(custom="2025-04")["times_normal_range"] < 1.5


def test_pulse_maths():
    days = pd.date_range("2024-01-01", periods=420, freq="D")
    demand = pd.Series(100.0, index=days)
    demand[days >= "2025-01-01"] = 103.0  # 3% higher than a year earlier
    temp = pd.Series(18.0, index=days)  # identical weather every day
    model = WeatherModel(b_hdd=0.07, b_cdd=0.1, b_wd=0.4, r2=0.8, n_months=80)
    pulse = electricity_pulse(demand, temp, model, 15.5, 22)
    assert pulse["raw"].iloc[-1] == pytest.approx(3.0)
    assert pulse["adjusted"].iloc[-1] == pytest.approx(3.0)  # no weather difference to remove


def test_compare_endpoint(client):
    body = client.get("/api/compare").json()
    keys = [s["key"] for s in body["shocks"]]
    assert keys == ["energy_2022", "covid_2020", "euro_2012", "gfc_2008"]  # newest first
    assert [s["default"] for s in body["shocks"]] == [False, True, False, False]
    energy = body["shocks"][0]
    assert not energy["steady"] and energy["after_5y"] is None  # not five years of data yet
    agreement = {sh["key"]: sh["gdp_agreement"] for sh in body["shocks"]}
    assert agreement == {
        "covid_2020": "Strong",
        "energy_2022": "GDP never fell",
        "euro_2012": "Moderate",
        "gfc_2008": "Weak",
    }
    with_custom = client.get("/api/compare", params={"custom": "2025-04"}).json()["shocks"]
    assert with_custom[-1]["key"] == "custom" and not with_custom[-1]["preset"]
    assert client.get("/api/compare", params={"custom": "1990-01"}).status_code == 422


def test_sensitivity_endpoint(client):
    body = client.get("/api/sensitivity", params={"shock": "gfc_2008"}).json()
    assert body["weightings"] == 231 and body["min_weight"] == 0.1
    assert body["latest_low"] <= body["latest_equal"] <= body["latest_high"]
    assert body["latest_high"] < 100  # 2008: not recovered under any weighting
    assert [s["kind"] for s in body["schemes"]][:2] == ["equal", "without"]
    assert len(body["band"]) > 200


def test_shocks_listed_newest_first(client):
    shocks = client.get("/api/shocks").json()
    assert [s["key"] for s in shocks] == ["energy_2022", "covid_2020", "euro_2012", "gfc_2008"]
    assert [s["key"] for s in shocks if s["default"]] == ["covid_2020"]


def test_custom_months_stop_at_the_latest_data(client):
    span = client.get("/api/custom-range").json()
    assert span["earliest"] == "2003-01"
    latest = pd.Period(span["latest"], "M")
    assert client.get("/api/recovery", params={"custom": str(latest)}).status_code == 200
    after = client.get("/api/recovery", params={"custom": str(latest + 1)})
    assert after.status_code == 422 and "latest month with data" in after.json()["detail"]
