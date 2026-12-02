"""INE (Spain's statistics office) Tempus API. No key required."""

from __future__ import annotations

import pandas as pd

from app.connectors.base import HttpClient, SourceError

BASE_URL = "https://servicios.ine.es/wstempus/js/ES/DATOS_SERIE/"


def fetch(client: HttpClient, series: str, last_n: int = 400) -> pd.Series:
    """Download the last `last_n` observations of a monthly INE series."""
    payload = client.get_json(BASE_URL + series, params={"nult": last_n})
    return parse(payload, series)


def parse(payload: dict, series: str = "") -> pd.Series:
    """Use INE's own year and month fields. As a fallback, read the millisecond timestamp in
    Madrid time: INE stamps midnight Madrid on the 1st, which is still the previous day in
    UTC, so a UTC reading would shift every value back one month."""
    rows = payload.get("Data") if isinstance(payload, dict) else None
    if not rows:
        raise SourceError(f"INE {series}: no observations returned")
    data = {}
    for row in rows:
        if row.get("Valor") is None:
            continue
        year, month = row.get("Anyo"), row.get("FK_Periodo")
        if isinstance(year, int) and isinstance(month, int) and 1 <= month <= 12:
            period = pd.Period(year=year, month=month, freq="M")
        else:
            stamp = pd.Timestamp(row["Fecha"], unit="ms", tz="UTC").tz_convert("Europe/Madrid")
            period = stamp.tz_localize(None).to_period("M")
        data[period] = float(row["Valor"])
    if not data:
        raise SourceError(f"INE {series}: all observations empty")
    return pd.Series(data, dtype=float).sort_index()
