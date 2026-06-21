"""A small cached HTTP client with backoff and a request-rate floor.

Used only on the live ingestion path (``civicgraph ingest --live``). The offline
demo replays committed snapshots, so this is never hit in tests. Design goals:

- **Cache to disk** keyed by (url, params) so re-runs and paging never refetch.
- **Respect FEC's 1,000 req/hr** via a minimum inter-request interval.
- **Back off** on 429 / 5xx with exponential delay, honoring ``Retry-After``.
"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any

import httpx


class CachedHTTPClient:
    def __init__(
        self,
        cache_dir: Path,
        *,
        rate_per_hour: int | None = None,
        timeout: float = 30.0,
        max_retries: int = 5,
        sleep=time.sleep,
    ) -> None:
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.min_interval = (3600.0 / rate_per_hour) if rate_per_hour else 0.0
        self.timeout = timeout
        self.max_retries = max_retries
        self._sleep = sleep
        self._last_request = 0.0

    def _cache_path(self, url: str, params: dict[str, Any] | None) -> Path:
        key = json.dumps({"url": url, "params": params or {}}, sort_keys=True)
        digest = hashlib.sha256(key.encode()).hexdigest()[:24]
        return self.cache_dir / f"{digest}.json"

    def _throttle(self) -> None:
        if self.min_interval <= 0:
            return
        elapsed = time.monotonic() - self._last_request
        if elapsed < self.min_interval:
            self._sleep(self.min_interval - elapsed)

    def get_json(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        cache_path = self._cache_path(url, params)
        if cache_path.exists():
            return json.loads(cache_path.read_text())

        delay = 1.0
        last_exc: Exception | None = None
        for _attempt in range(self.max_retries):
            self._throttle()
            try:
                resp = httpx.get(url, params=params, headers=headers, timeout=self.timeout)
                self._last_request = time.monotonic()
                if resp.status_code in (429, 500, 502, 503, 504):
                    retry_after = resp.headers.get("Retry-After")
                    wait = float(retry_after) if retry_after else delay
                    self._sleep(wait)
                    delay = min(delay * 2, 60.0)
                    continue
                resp.raise_for_status()
                data = resp.json()
            except (
                httpx.TransportError,
                httpx.HTTPStatusError,
            ) as exc:  # pragma: no cover - network
                last_exc = exc
                self._sleep(delay)
                delay = min(delay * 2, 60.0)
                continue
            cache_path.write_text(json.dumps(data))
            return data

        raise RuntimeError(f"GET {url} failed after {self.max_retries} retries") from last_exc

    def post_json(
        self,
        url: str,
        body: dict[str, Any],
        headers: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        cache_path = self._cache_path(url, body)
        if cache_path.exists():
            return json.loads(cache_path.read_text())

        delay = 1.0
        last_exc: Exception | None = None
        for _ in range(self.max_retries):
            self._throttle()
            try:
                resp = httpx.post(url, json=body, headers=headers, timeout=self.timeout)
                self._last_request = time.monotonic()
                if resp.status_code in (429, 500, 502, 503, 504):
                    retry_after = resp.headers.get("Retry-After")
                    wait = float(retry_after) if retry_after else delay
                    self._sleep(wait)
                    delay = min(delay * 2, 60.0)
                    continue
                resp.raise_for_status()
                data = resp.json()
            except (
                httpx.TransportError,
                httpx.HTTPStatusError,
            ) as exc:  # pragma: no cover - network
                last_exc = exc
                self._sleep(delay)
                delay = min(delay * 2, 60.0)
                continue
            cache_path.write_text(json.dumps(data))
            return data

        raise RuntimeError(f"POST {url} failed after {self.max_retries} retries") from last_exc
