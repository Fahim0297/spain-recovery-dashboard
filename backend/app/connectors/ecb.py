"""ECB Data Portal API (SDMX, CSV format). No key required."""

from __future__ import annotations

import csv
import io

import pandas as pd

from app.connectors.base import HttpClient, SourceError

BASE_URL = "https://data-api.ecb.europa.eu/service/data/"


def fetch(client: HttpClient, dataset: str, key: str, since: str = "2000-01") -> pd.Series:
    text = client.get_text(
        f"{BASE_URL}{dataset}/{key}", params={"format": "csvdata", "startPeriod": since}
    )
    return parse_csv(text, key)


def fetch_spread(
    client: HttpClient, dataset: str, minuend: str, subtrahend: str, scale: float, since: str
) -> pd.Series:
    """Difference between two series (for example Spain minus Germany), times `scale`."""
    a = fetch(client, dataset, minuend, since)
    b = fetch(client, dataset, subtrahend, since)
    spread = (a - b).dropna() * scale
    if spread.empty:
        raise SourceError(f"ECB {dataset}: the two series do not overlap")
    return spread


def parse_csv(text: str, key: str = "") -> pd.Series:
    rows = list(csv.DictReader(io.StringIO(text)))
    if not rows or "TIME_PERIOD" not in rows[0] or "OBS_VALUE" not in rows[0]:
        raise SourceError(f"ECB {key}: unexpected response shape")
    data = {pd.Period(r["TIME_PERIOD"], "M"): float(r["OBS_VALUE"]) for r in rows if r["OBS_VALUE"]}
    if not data:
        raise SourceError(f"ECB {key}: no observations returned")
    return pd.Series(data, dtype=float).sort_index()
