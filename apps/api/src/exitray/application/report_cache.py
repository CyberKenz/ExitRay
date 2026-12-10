"""In-process TTL cache for report payloads (Minggu 2 skeleton).

Redis cache-aside replaces this in production (docs/architecture.md);
the interface (get/set/clear) stays the same. TTL default 60s matches
the report SWR window in the API design.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any


class TTLCache:
    def __init__(
        self,
        ttl_seconds: float = 60.0,
        clock: Callable[[], float] = time.monotonic,
        maxsize: int | None = None,
    ) -> None:
        self._ttl = ttl_seconds
        self._clock = clock
        self._maxsize = maxsize
        self._store: dict[tuple[str, str], tuple[float, dict[str, Any]]] = {}

    def get(self, key: tuple[str, str]) -> dict[str, Any] | None:
        entry = self._store.get(key)
        if entry is None:
            return None
        expires_at, payload = entry
        if self._clock() >= expires_at:
            del self._store[key]
            return None
        return payload

    def set(self, key: tuple[str, str], payload: dict[str, Any]) -> None:
        if self._maxsize is not None and key not in self._store:
            while len(self._store) >= self._maxsize:
                oldest = next(iter(self._store))
                del self._store[oldest]
        self._store[key] = (self._clock() + self._ttl, payload)

    def clear(self) -> None:
        self._store.clear()
