"""Eurostat dissemination API (JSON-stat 2.0). No key required."""

from __future__ import annotations

import pandas as pd

from app.connectors.base import HttpClient, SourceError

BASE_URL = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"


def fetch(client: HttpClient, dataset: str, filters: dict[str, str], since: str) -> pd.Series:
    """Download one series. `since` is "YYYY-MM" for monthly or "YYYY-Qn" for quarterly data."""
    payload = client.get_json(BASE_URL + dataset, params={**filters, "sinceTimePeriod": since})
    return parse(payload, dataset)


def parse(payload: dict, dataset: str = "") -> pd.Series:
    """Turn a JSON-stat response into a Series indexed by pandas Periods.

    The filters must narrow every dimension except time to a single value; otherwise the
    values would be a mix of several series, so we refuse rather than guess.
    """
    if "error" in payload:
        raise SourceError(f"Eurostat {dataset}: {payload['error']}")
    try:
        dims, sizes = payload["id"], payload["size"]
        time_index = payload["dimension"]["time"]["category"]["index"]
        values = payload["value"]
    except KeyError as exc:
        raise SourceError(f"Eurostat {dataset}: unexpected response shape") from exc

    ambiguous = [d for d, s in zip(dims, sizes, strict=True) if d != "time" and s != 1]
    if ambiguous:
        raise SourceError(f"Eurostat {dataset}: filters match several series ({ambiguous})")

    position_to_label = {pos: label for label, pos in time_index.items()}
    data = {pd.Period(position_to_label[int(pos)]): float(v) for pos, v in values.items()}
    if not data:
        raise SourceError(f"Eurostat {dataset}: no observations returned")
    return pd.Series(data, dtype=float).sort_index()
