"""Red Electrica (REE) REData API: Spain's electricity demand. No key required.

REE blocks bursts of requests, so callers should give the HttpClient a minimum
interval for apidatos.ree.es (see app.refresh).
"""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from app.connectors.base import HttpClient, SourceError

BASE_URL = "https://apidatos.ree.es/en/datos/"
HOST = "apidatos.ree.es"
MAX_DAYS_PER_CALL = 365  # daily data: one year per request
MAX_MONTHS_PER_CALL = 24  # monthly data: two years per request


def fetch_daily(client: HttpClient, endpoint: str, start: date, end: date) -> pd.Series:
    """Daily demand in GWh, indexed by date."""
    parts = []
    chunk_start = start
    while chunk_start <= end:
        chunk_end = min(chunk_start + timedelta(days=MAX_DAYS_PER_CALL - 1), end)
        parts.append(_call(client, endpoint, chunk_start, chunk_end, "day"))
        chunk_start = chunk_end + timedelta(days=1)
    daily = pd.concat(parts).sort_index()
    daily.index = pd.DatetimeIndex(daily.index).normalize()
    return daily[~daily.index.duplicated(keep="last")]


def fetch_monthly(client: HttpClient, endpoint: str, start: date, end: date) -> pd.Series:
    """Monthly demand in GWh, indexed by month. The current month may be incomplete."""
    parts = []
    month = pd.Period(start, "M")
    last = pd.Period(end, "M")
    while month <= last:
        chunk_last = min(month + MAX_MONTHS_PER_CALL - 1, last)
        chunk = _call(
            client, endpoint, month.start_time.date(), chunk_last.end_time.date(), "month"
        )
        chunk.index = pd.DatetimeIndex(chunk.index).to_period("M")
        parts.append(chunk)
        month = chunk_last + 1
    monthly = pd.concat(parts).sort_index()
    return monthly[~monthly.index.duplicated(keep="last")]


def _call(client: HttpClient, endpoint: str, start: date, end: date, trunc: str) -> pd.Series:
    payload = client.get_json(
        BASE_URL + endpoint,
        params={
            "start_date": f"{start.isoformat()}T00:00",
            "end_date": f"{end.isoformat()}T23:59",
            "time_trunc": trunc,
        },
    )
    return parse(payload)


def parse(payload: dict) -> pd.Series:
    """REE returns values in MWh with local timestamps such as 2019-01-01T00:00:00.000+01:00."""
    if "errors" in payload:
        raise SourceError(f"REE: {payload['errors']}")
    try:
        values = payload["included"][0]["attributes"]["values"]
    except (KeyError, IndexError) as exc:
        raise SourceError("REE: unexpected response shape") from exc
    if not values:
        raise SourceError("REE: no observations returned")
    # Keep the local calendar date: drop the UTC offset instead of converting.
    data = {pd.Timestamp(v["datetime"][:10]): float(v["value"]) / 1000 for v in values}
    return pd.Series(data, dtype=float).sort_index()
