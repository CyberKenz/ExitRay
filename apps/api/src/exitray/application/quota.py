"""Deep scan quota counter (in-memory for MVP; Redis in production)."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from threading import Lock
from typing import Any

from exitray.config import load_risk_config

logger = logging.getLogger(__name__)


@dataclass
class QuotaState:
    """Quota counters for a device."""
    daily_count: int = 0
    daily_reset: float = 0.0
    hourly_count: int = 0
    hourly_reset: float = 0.0


@dataclass
class GlobalQuotaState:
    """Global quota counters."""
    daily_count: int = 0
    daily_reset: float = 0.0


class QuotaCounter:
    """
    Deep scan quota enforcement.
    Limits (from config/risk.yaml):
    - 15/day global
    - 10/day per device
    - 3/hour per device
    """

    def __init__(self, config_path: str = "config/risk.yaml") -> None:
        try:
            self._config = load_risk_config(config_path)
        except (OSError, ValueError) as exc:
            # Startup boundary: a missing/broken risk config must not kill the
            # API. Quotas fall back to the documented defaults and the error is
            # logged once; /health still answers.
            logger.error("risk config unavailable for quota (%s); using defaults", exc)
            self._config = {}
        quota_cfg = self._config.get("quota", {})
        self._global_limit = quota_cfg.get("deep_global_per_day", 15)
        self._device_daily_limit = quota_cfg.get("deep_per_device_per_day", 10)
        self._device_hourly_limit = quota_cfg.get("deep_per_device_per_hour", 3)

        self._global = GlobalQuotaState()
        self._devices: dict[str, QuotaState] = {}
        self._lock = Lock()

    def _now(self) -> float:
        return time.time()

    def _reset_if_needed(self, state: QuotaState, window_sec: int, reset_attr: str) -> None:
        now = self._now()
        reset_time = getattr(state, reset_attr)
        if now - reset_time >= window_sec:
            setattr(state, reset_attr, now)
            if window_sec == 86400:  # daily
                state.daily_count = 0
            elif window_sec == 3600:  # hourly
                state.hourly_count = 0

    def _reset_global_if_needed(self) -> None:
        now = self._now()
        if now - self._global.daily_reset >= 86400:
            self._global.daily_reset = now
            self._global.daily_count = 0

    def check_quota(self, device_id: str) -> tuple[bool, str | None]:
        """
        Check if device can perform deep scan.
        Returns: (allowed, error_message)
        """
        with self._lock:
            self._reset_global_if_needed()

            # Global daily limit
            if self._global.daily_count >= self._global_limit:
                return False, f"Global daily deep-scan limit ({self._global_limit}) reached"

            # Device state
            if device_id not in self._devices:
                self._devices[device_id] = QuotaState(
                    daily_reset=self._now(),
                    hourly_reset=self._now(),
                )

            state = self._devices[device_id]
            self._reset_if_needed(state, 86400, "daily_reset")
            self._reset_if_needed(state, 3600, "hourly_reset")

            # Device daily limit
            if state.daily_count >= self._device_daily_limit:
                return False, f"Device daily deep-scan limit ({self._device_daily_limit}) reached"

            # Device hourly limit
            if state.hourly_count >= self._device_hourly_limit:
                return False, f"Device hourly deep-scan limit ({self._device_hourly_limit}) reached"

            return True, None

    def consume(self, device_id: str) -> None:
        """Consume one deep scan quota for device."""
        with self._lock:
            self._reset_global_if_needed()
            self._global.daily_count += 1

            if device_id not in self._devices:
                self._devices[device_id] = QuotaState(
                    daily_reset=self._now(),
                    hourly_reset=self._now(),
                )

            state = self._devices[device_id]
            self._reset_if_needed(state, 86400, "daily_reset")
            self._reset_if_needed(state, 3600, "hourly_reset")

            state.daily_count += 1
            state.hourly_count += 1

    def get_status(self, device_id: str) -> dict[str, Any]:
        """Get quota status for device."""
        with self._lock:
            self._reset_global_if_needed()

            if device_id not in self._devices:
                self._devices[device_id] = QuotaState(
                    daily_reset=self._now(),
                    hourly_reset=self._now(),
                )

            state = self._devices[device_id]
            self._reset_if_needed(state, 86400, "daily_reset")
            self._reset_if_needed(state, 3600, "hourly_reset")

            return {
                "global": {
                    "used": self._global.daily_count,
                    "limit": self._global_limit,
                    "remaining": max(0, self._global_limit - self._global.daily_count),
                },
                "device": {
                    "used_daily": state.daily_count,
                    "limit_daily": self._device_daily_limit,
                    "remaining_daily": max(0, self._device_daily_limit - state.daily_count),
                    "used_hourly": state.hourly_count,
                    "limit_hourly": self._device_hourly_limit,
                    "remaining_hourly": max(0, self._device_hourly_limit - state.hourly_count),
                },
            }


# Singleton instance
_quota_counter: QuotaCounter | None = None


def get_quota_counter(config_path: str = "config/risk.yaml") -> QuotaCounter:
    global _quota_counter
    if _quota_counter is None:
        _quota_counter = QuotaCounter(config_path)
    return _quota_counter