"""Shared provider resilience: circuit breaker (ADR-0008 operational frugality).

One breaker instance per provider. After `failure_threshold` consecutive
failures the circuit opens for `reset_timeout_s` (or the provider's
Retry-After when larger); calls fail fast with CircuitOpenError, which is an
httpx.HTTPError so existing graceful-degradation handling applies (partial
report / 503, never a fabricated score).
"""

from __future__ import annotations

import time
from collections.abc import Callable

import httpx


class CircuitOpenError(httpx.HTTPError):
    """Raised when a provider circuit is open; treated as provider failure."""


class CircuitBreaker:
    def __init__(
        self,
        failure_threshold: int = 3,
        reset_timeout_s: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._threshold = failure_threshold
        self._reset_s = reset_timeout_s
        self._clock = clock
        self._failures = 0
        self._open_until = 0.0

    def allow(self) -> bool:
        return self._clock() >= self._open_until

    def check(self) -> None:
        if not self.allow():
            raise CircuitOpenError("provider circuit open")

    def record_success(self) -> None:
        self._failures = 0
        self._open_until = 0.0

    def record_failure(self, retry_after_s: float | None = None) -> None:
        self._failures += 1
        if self._failures >= self._threshold:
            wait = self._reset_s
            if retry_after_s is not None:
                wait = max(wait, retry_after_s)
            self._open_until = self._clock() + wait
            self._failures = 0


def parse_retry_after(headers: httpx.Headers) -> float | None:
    """Parse Retry-After delta-seconds; HTTP-date form is ignored (None)."""
    raw = headers.get("Retry-After")
    if raw is None:
        return None
    try:
        return max(0.0, float(raw))
    except ValueError:
        return None
