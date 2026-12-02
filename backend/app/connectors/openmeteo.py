"""Open-Meteo historical weather API: daily mean temperature. No key required."""

from __future__ import annotations

from datetime import date

import pandas as pd

from app.config import City
from app.connectors.base import HttpClient, SourceError

BASE_URL = "https://archive-api.open-meteo.com/v1/archive"
HOST = "archive-api.open-meteo.com"


def fetch_city(client: HttpClient, city: City, start: date, end: date) -> pd.Series:
    payload = client.get_json(
        BASE_URL,
        params={
            "latitude": city.lat,
            "longitude": city.lon,
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "daily": "temperature_2m_mean",
            "timezone": "Europe/Madrid",
        },
    )
    return parse(payload, city.name)


def fetch_weighted_temperature(
    client: HttpClient, cities: list[City], start: date, end: date
) -> pd.Series:
    """Population-weighted daily mean temperature across the given cities."""
    total = sum(c.weight for c in cities)
    frames = [fetch_city(client, c, start, end) * (c.weight / total) for c in cities]
    combined = pd.concat(frames, axis=1)
    # Only keep days where every city has a reading, so the weights stay valid.
    return combined.dropna().sum(axis=1)


def parse(payload: dict, city: str = "") -> pd.Series:
    if payload.get("error"):
        raise SourceError(f"Open-Meteo {city}: {payload.get('reason', 'error')}")
    try:
        daily = payload["daily"]
        series = pd.Series(daily["temperature_2m_mean"], index=pd.to_datetime(daily["time"]))
    except KeyError as exc:
        raise SourceError(f"Open-Meteo {city}: unexpected response shape") from exc
    series = series.dropna().astype(float)
    if series.empty:
        raise SourceError(f"Open-Meteo {city}: no observations returned")
    return series
