"""Fetch every series from its source and store it in the local cache.

Run from the backend folder:
    python -m app.refresh              # update the cache from the live sources
    python -m app.refresh --snapshot   # ...and rewrite the bundled snapshot

A failing source never stops the others: its error is logged and its last good data stays
in the cache, where the dashboard shows it as stale.
"""

from __future__ import annotations

import argparse
import logging
from dataclasses import dataclass
from datetime import date, timedelta

import pandas as pd

from app.config import Indicator, Registry, load_registry
from app.connectors import ecb, eurostat, ine, openmeteo, ree
from app.connectors.base import HttpClient, SourceError
from app.store import Store
from app.weather import complete_month_totals, monthly_degree_days

log = logging.getLogger(__name__)

# Seconds between calls to the same host: REE and Open-Meteo block bursts of requests.
MIN_INTERVAL = {ree.HOST: 3.0, openmeteo.HOST: 1.0}
DAILY_LOOKBACK_MONTHS = 2  # daily sources: re-fetch the last two full months plus this one
ELECTRICITY_HISTORY_START = date(2011, 1, 1)  # first year REE serves
WEATHER_HISTORY_START = date(2010, 1, 1)  # one extra year for year-on-year comparisons
DAILY_HISTORY_DAYS = 800  # two years: a full year of "last 4 weeks vs a year earlier"
REFETCH_DAYS = 7  # re-read the last week of daily data in case of late revisions


@dataclass
class Outcome:
    series_id: str
    ok: bool
    message: str


def refresh_all(
    registry: Registry, store: Store, client: HttpClient | None = None, today: date | None = None
) -> list[Outcome]:
    own_client = client is None  # tests pass a fake client; close only one made here
    client = client or HttpClient(min_interval=MIN_INTERVAL)
    today = today or date.today()
    try:
        outcomes = [
            _guard(store, ind.id, lambda ind=ind: _refresh_indicator(client, store, ind, today))
            for ind in registry.indicators
        ]
        outcomes.append(
            _guard(store, "weather", lambda: _refresh_weather(client, store, registry, today))
        )
    finally:
        if own_client:
            client.close()
    return outcomes


def _guard(store: Store, series_id: str, task) -> Outcome:
    """Run one fetch; on failure log it and keep the previous data."""
    try:
        message = task()
        store.log_fetch(series_id, True, message)
        return Outcome(series_id, True, message)
    except SourceError as exc:
        message = str(exc)
    except Exception as exc:  # unexpected data shape: never let one source stop the rest
        log.exception("%s: unexpected error", series_id)
        message = f"unexpected error: {type(exc).__name__}: {exc}"
    store.log_fetch(series_id, False, message)
    log.warning("%s: %s (keeping last good data)", series_id, message)
    return Outcome(series_id, False, message)


def _refresh_indicator(client: HttpClient, store: Store, ind: Indicator, today: date) -> str:
    src = ind.source
    if src.type == "eurostat":
        since = "2000-Q1" if ind.frequency == "quarterly" else "2000-01"
        data = eurostat.fetch(client, src.dataset, src.filters, since)
    elif src.type == "ine":
        data = ine.fetch(client, src.series)
    elif src.type == "ecb":
        data = ecb.fetch_spread(
            client,
            src.dataset,
            src.series["minuend"],
            src.series["subtrahend"],
            src.scale,
            "2000-01",
        )
    elif src.type == "ree":
        return _refresh_electricity(client, store, ind, today)
    else:  # pragma: no cover - the registry validator rejects unknown types
        raise SourceError(f"unknown source type {src.type}")
    store.save(ind.id, data, ind.frequency)
    return f"{len(data)} observations, latest {data.index[-1]}"


def _window_start(today: date) -> date:
    return (pd.Period(today, "M") - DAILY_LOOKBACK_MONTHS).start_time.date()


def _daily_start(existing: pd.Series, today: date, history_start: date) -> date:
    """Where to start fetching a daily series: far enough back to fill any gap since the
    last refresh (the app may have been off for weeks), and always the recent full months."""
    if existing.empty or existing.index.min().date() > history_start:
        return history_start
    resume = existing.index.max().date() - timedelta(days=REFETCH_DAYS)
    return min(resume, _window_start(today))


def _refresh_electricity(client: HttpClient, store: Store, ind: Indicator, today: date) -> str:
    """Daily demand for recent months; monthly totals only for complete months.

    The monthly history comes from the snapshot (or one-off from REE if the cache is
    empty); after that only recent days are fetched, which keeps REE requests to a minimum.
    """
    raw_id, daily_id = f"{ind.id}_raw", f"{ind.id}_daily"
    if store.load(raw_id).empty:
        history = ree.fetch_monthly(client, ind.source.endpoint, ELECTRICITY_HISTORY_START, today)
        current = pd.Period(today, "M")
        store.save(raw_id, history[history.index < current], "monthly")
    start = _daily_start(store.load(daily_id), today, today - timedelta(days=DAILY_HISTORY_DAYS))
    daily = ree.fetch_daily(client, ind.source.endpoint, start, today)
    store.save(daily_id, daily, "daily", replace=False)
    months = complete_month_totals(store.load(daily_id))
    if months.empty:
        raise SourceError("REE: no complete month in the daily data yet")
    store.save(raw_id, months, "monthly", replace=False)
    # REE's monthly figures include the current, unfinished month: keep complete months only.
    raw = store.load(raw_id)
    store.save(raw_id, raw[raw.index <= months.index[-1]], "monthly")
    return f"daily to {daily.index[-1].date()}, complete months to {months.index[-1]}"


def _refresh_weather(client: HttpClient, store: Store, registry: Registry, today: date) -> str:
    """Population-weighted temperature -> monthly heating and cooling degree-days."""
    w = registry.weather
    end = today - timedelta(days=1)
    start = _daily_start(store.load("weather_temperature_daily"), today, WEATHER_HISTORY_START)
    temps = openmeteo.fetch_weighted_temperature(client, w.cities, start, end)
    store.save("weather_temperature_daily", temps, "daily", replace=False)
    degree_days = monthly_degree_days(
        store.load("weather_temperature_daily"), w.heating_base_c, w.cooling_base_c
    )
    if degree_days.empty:
        raise SourceError("Open-Meteo: no complete month of temperatures yet")
    store.save("weather_hdd", degree_days["hdd"], "monthly", replace=False)
    store.save("weather_cdd", degree_days["cdd"], "monthly", replace=False)
    return f"temperatures to {temps.index[-1].date()}, degree-days to {degree_days.index[-1]}"


def main() -> None:
    parser = argparse.ArgumentParser(description="Refresh the local data cache.")
    parser.add_argument("--snapshot", action="store_true", help="also rewrite data/snapshot/")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    registry, store = load_registry(), Store()
    if store.is_empty():
        print(f"Seeded cache with {store.seed_from_snapshot()} series from the snapshot")
    for o in refresh_all(registry, store):
        print(f"{'OK  ' if o.ok else 'FAIL'} {o.series_id:28} {o.message}")
    if args.snapshot:
        store.export_snapshot(notes="python -m app.refresh --snapshot")
        print("Snapshot written to data/snapshot/")


if __name__ == "__main__":
    main()
