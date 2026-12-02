"""Connector parsing, tested on real (trimmed) API responses saved in tests/fixtures/.
No network access is needed."""

import json
from pathlib import Path

import httpx2
import pandas as pd
import pytest

from app.connectors import ecb, eurostat, ine, openmeteo, ree
from app.connectors.base import HttpClient, SourceError

FIXTURES = Path(__file__).parent / "fixtures"


def load(name):
    text = (FIXTURES / name).read_text(encoding="utf-8")
    return json.loads(text) if name.endswith(".json") else text


# ---------- Eurostat ----------


def test_eurostat_monthly_parses_to_periods():
    s = eurostat.parse(load("eurostat_une_rt_m.json"))
    assert s.index.freqstr == "M"
    assert s.index[0] == pd.Period("2026-05", "M")
    assert s.between(0, 50).all()  # unemployment rate in %


def test_eurostat_quarterly_parses_to_quarters():
    s = eurostat.parse(load("eurostat_namq_10_gdp.json"))
    assert s.index.freqstr.startswith("Q")
    assert s.index[0] == pd.Period("2025Q3", "Q")


def test_eurostat_rejects_ambiguous_filters():
    payload = load("eurostat_une_rt_m.json")
    payload["size"][payload["id"].index("geo")] = 2  # pretend two countries matched
    with pytest.raises(SourceError, match="several series"):
        eurostat.parse(payload)


def test_eurostat_error_payload():
    with pytest.raises(SourceError):
        eurostat.parse({"error": {"label": "Dataset not found"}})


# ---------- INE ----------


def test_ine_uses_its_own_month_fields():
    payload = load("ine_EOT25.json")
    s = ine.parse(payload)
    expected = [pd.Period(year=r["Anyo"], month=r["FK_Periodo"], freq="M") for r in payload["Data"]]
    assert list(s.index) == expected


def test_ine_timestamp_fallback_reads_madrid_time():
    # 1782856800000 ms = 30 Jun 2026 22:00 UTC = 1 Jul 2026 00:00 in Madrid -> July
    s = ine.parse({"Data": [{"Fecha": 1782856800000, "Valor": 1.0}]})
    assert s.index[0] == pd.Period("2026-07", "M")


def test_ine_empty():
    with pytest.raises(SourceError):
        ine.parse({"Data": []})


# ---------- REE ----------


def test_ree_keeps_local_dates_across_clock_change():
    s = ree.parse(load("ree_daily.json"))
    # The fixture spans the 29 March 2026 switch to summer time: dates must stay consecutive.
    assert list(s.index) == list(pd.date_range("2026-03-27", "2026-04-02", freq="D"))
    assert s.between(400, 1200).all()  # daily demand in GWh


def test_ree_error_payload():
    with pytest.raises(SourceError):
        ree.parse({"errors": [{"code": 500, "detail": "boom"}]})


# ---------- ECB ----------


def test_ecb_csv():
    s = ecb.parse_csv(load("ecb_irs_es.csv"))
    assert s.index.freqstr == "M" and s.between(0, 15).all()  # yields in %


def test_ecb_malformed():
    with pytest.raises(SourceError):
        ecb.parse_csv("not,a,real\nresponse,at,all")


# ---------- Open-Meteo ----------


def test_openmeteo():
    s = openmeteo.parse(load("openmeteo_madrid.json"))
    assert len(s) == 5 and s.between(-20, 30).all()


def test_openmeteo_error():
    with pytest.raises(SourceError, match="limit"):
        openmeteo.parse({"error": True, "reason": "Daily API request limit exceeded"})


# ---------- HTTP retries ----------


def _client(responses):
    calls = iter(responses)

    def handler(request):
        return httpx2.Response(next(calls), json={"ok": True})

    return HttpClient(retries=2, backoff=0, transport=httpx2.MockTransport(handler))


def test_retries_temporary_errors_then_succeeds():
    assert _client([503, 429, 200]).get_json("https://example.org/x") == {"ok": True}


def test_gives_up_after_retries():
    with pytest.raises(SourceError, match="503"):
        _client([503, 503, 503]).get_json("https://example.org/x")


def test_does_not_retry_permanent_errors():
    with pytest.raises(SourceError, match="404"):
        _client([404, 200]).get_json("https://example.org/x")
