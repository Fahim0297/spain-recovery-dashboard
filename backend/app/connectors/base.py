"""Shared HTTP plumbing for all data sources: retries, backoff and polite pacing."""

from __future__ import annotations

import logging
import time
from typing import Any
from urllib.parse import urlparse

import httpx2

log = logging.getLogger(__name__)

USER_AGENT = "spain-recovery-dashboard/0.1 (prototype; public statistics)"

# Status codes worth retrying: rate limits, bot filters and temporary outages.
RETRYABLE = {403, 408, 429, 500, 502, 503, 504}


class SourceError(Exception):
    """Raised when a data source cannot be reached or returns unusable data."""


class HttpClient:
    """Small wrapper around httpx2 with retries and a minimum gap between calls per host.

    Some sources (Red Electrica, Open-Meteo) block clients that send bursts of requests,
    so every request to the same host waits at least `min_interval` seconds.
    """

    def __init__(
        self,
        min_interval: dict[str, float] | None = None,
        retries: int = 3,
        backoff: float = 5.0,
        timeout: float = 30.0,
        transport: httpx2.BaseTransport | None = None,  # lets tests simulate responses
    ) -> None:
        self.min_interval = min_interval or {}
        self.retries = retries
        self.backoff = backoff
        self._last_call: dict[str, float] = {}
        self._client = httpx2.Client(
            timeout=timeout,
            headers={"User-Agent": USER_AGENT},
            follow_redirects=True,
            transport=transport,
        )

    def get(self, url: str, params: dict[str, Any] | None = None) -> httpx2.Response:
        host = urlparse(url).netloc
        last_error: Exception | None = None
        for attempt in range(self.retries + 1):
            self._wait_for_turn(host)
            try:
                response = self._client.get(url, params=params)
                if response.status_code == 200:
                    return response
                last_error = SourceError(f"{host} returned HTTP {response.status_code}")
                if response.status_code not in RETRYABLE:
                    break
            except httpx2.HTTPError as exc:  # network errors, timeouts, disconnects
                last_error = SourceError(f"{host}: {type(exc).__name__}")
            if attempt < self.retries:
                delay = self.backoff * 2**attempt
                log.warning("%s (attempt %d), retrying in %.0fs", last_error, attempt + 1, delay)
                time.sleep(delay)
        raise last_error or SourceError(f"{host}: request failed")

    def get_json(self, url: str, params: dict[str, Any] | None = None) -> Any:
        response = self.get(url, params)
        try:
            return response.json()
        except ValueError as exc:
            raise SourceError(f"{urlparse(url).netloc} returned invalid JSON") from exc

    def get_text(self, url: str, params: dict[str, Any] | None = None) -> str:
        return self.get(url, params).text

    def close(self) -> None:
        self._client.close()

    def _wait_for_turn(self, host: str) -> None:
        gap = self.min_interval.get(host, 0.0)
        elapsed = time.monotonic() - self._last_call.get(host, float("-inf"))
        if elapsed < gap:
            time.sleep(gap - elapsed)
        self._last_call[host] = time.monotonic()
