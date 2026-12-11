"""Deep-scan RPC adapter: Helius when configured, public RPC as fallback.

Budget rules (AGENTS.md): Helius is the scarce resource. Requests use a short
per-call timeout, retry at most twice per endpoint with exponential backoff,
and fall back to public Solana RPC endpoints when Helius is missing, disabled
(USE_PUBLIC_RPC=true), or failing. Any error bound for logs/exceptions is
redacted so the API key can never leak.

Circuit breaker: endpoints returning 403/429/timeout enter 60s cooldown.
Endpoint list configurable via SOLANA_RPC_ENDPOINTS (comma-separated).
"""

from __future__ import annotations

import asyncio
import base64
import logging
import os
import re
import time
from decimal import Decimal
from typing import Any, Self

import httpx

from exitray.config import Settings
from exitray.ports.deep import (
    AccountInfo,
    DeepScanProvider,
    HolderInfo,
)

# Default public fallbacks, used when SOLANA_RPC_ENDPOINTS not set.
# Probe 2026-12-11 (scripts/probe_upstreams.py): publicnode returns 403
# "Indexed requests require a personal token" and ankr-public fails DNS /
# 403 without a key — both proven unusable without credentials, so they
# are NOT defaults. api.mainnet-beta.solana.com answers getTokenSupply /
# getMultipleAccounts (200) and fails getTokenLargestAccounts fast (429),
# which the deep scan handles via the RugCheck holders fallback.
DEFAULT_PUBLIC_ENDPOINTS: tuple[str, ...] = (
    "https://api.mainnet-beta.solana.com",
)

# Per-request budget: the whole deep scan is additionally capped by the API.
RPC_TIMEOUT_S = 4.0
RPC_CONNECT_TIMEOUT_S = 3.0
RPC_ATTEMPTS_PER_ENDPOINT = 1
RPC_BACKOFF_BASE_S = 0.25

# Circuit breaker: cooldown after 403/429/timeout
CB_COOLDOWN_S = 60.0
CB_TRIGGER_CODES = {403, 429}
CB_TRIGGER_EXCEPTIONS = (httpx.TimeoutException, httpx.ConnectError)

# Total budget per RPC call (all endpoints combined)
RPC_TOTAL_BUDGET_S = 12.0

# Max concurrent RPC calls to avoid overwhelming endpoints
RPC_MAX_CONCURRENCY = 2


def _truthy(value: str | None) -> bool:
    return (value or "").strip().lower() in {"1", "true", "yes", "on"}


def _parse_endpoints(env_value: str | None) -> list[str]:
    """Parse comma-separated endpoint list from env, stripping whitespace."""
    if not env_value:
        return []
    return [e.strip() for e in env_value.split(",") if e.strip()]


class _CircuitBreaker:
    """Simple per-endpoint circuit breaker with cooldown."""

    def __init__(self, cooldown_s: float = CB_COOLDOWN_S) -> None:
        self._cooldown_s = cooldown_s
        self._open_until: dict[str, float] = {}

    def is_open(self, endpoint: str) -> bool:
        until = self._open_until.get(endpoint, 0.0)
        return time.monotonic() < until

    def trip(self, endpoint: str) -> None:
        self._open_until[endpoint] = time.monotonic() + self._cooldown_s

    def record_success(self, endpoint: str) -> None:
        self._open_until.pop(endpoint, None)


# Shared across adapter instances: a per-scan breaker would reset every
# scan and never protect later scans from a proven-bad endpoint.
_SHARED_CB = _CircuitBreaker()


class HeliusDeepScanAdapter(DeepScanProvider):
    """Solana JSON-RPC adapter for deep scan data with public fallback."""

    def __init__(self, settings: Settings, client: httpx.AsyncClient | None = None) -> None:
        self._settings = settings
        self._client = client or httpx.AsyncClient(
            timeout=httpx.Timeout(RPC_TIMEOUT_S, connect=RPC_CONNECT_TIMEOUT_S)
        )
        self._own_client = client is None
        self._endpoints = self._build_endpoints()
        self._base_url = self._endpoints[0] if self._endpoints else ""
        self._cb = _SHARED_CB
        self._semaphore = asyncio.Semaphore(RPC_MAX_CONCURRENCY)

    def _build_endpoints(self) -> list[str]:
        """Helius → Alchemy → Ankr → custom → env list → public fallbacks."""
        use_public = _truthy(os.environ.get("USE_PUBLIC_RPC"))
        endpoints: list[str] = []
        # Helius (primary paid provider)
        helius_key = (self._settings.helius_api_key or "").strip()
        if helius_key and not use_public:
            endpoints.append(f"https://mainnet.helius-rpc.com/?api-key={helius_key}")
        # Alchemy (secondary paid provider)
        alchemy_key = (self._settings.alchemy_api_key or "").strip()
        if alchemy_key and not use_public:
            endpoints.append(f"https://solana-mainnet.g.alchemy.com/v2/{alchemy_key}")
        # Custom RPC URL
        custom = os.environ.get("SOLANA_RPC_URL", "").strip()
        if custom:
            endpoints.append(custom)
        # Ankr with API key (higher priority than public); paid, so it is
        # skipped under USE_PUBLIC_RPC like Helius/Alchemy.
        ankr_key = os.environ.get("ANKR_API_KEY", "").strip()
        if ankr_key and not use_public:
            endpoints.append(f"https://public-api.ankr.com/solana?api_key={ankr_key}")
        # SOLANA_RPC_ENDPOINTS takes priority over defaults
        env_eps = _parse_endpoints(os.environ.get("SOLANA_RPC_ENDPOINTS"))
        if env_eps:
            endpoints.extend(env_eps)
        else:
            endpoints.extend(DEFAULT_PUBLIC_ENDPOINTS)
        # Deduplicate while keeping priority order.
        seen: set[str] = set()
        ordered: list[str] = []
        for endpoint in endpoints:
            if endpoint not in seen:
                seen.add(endpoint)
                ordered.append(endpoint)
        # Log effective endpoint configuration at startup
        if not hasattr(HeliusDeepScanAdapter, "_logged_endpoints"):
            HeliusDeepScanAdapter._logged_endpoints = True
            logging.getLogger(__name__).info(
                "RPC endpoints configured: %s (helius=%s alchemy=%s ankr=%s use_public=%s)",
                [self._host(e) for e in ordered],
                bool(helius_key),
                bool(alchemy_key),
                bool(ankr_key),
                use_public,
            )
        return ordered or list(DEFAULT_PUBLIC_ENDPOINTS)

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *args: object) -> None:
        if self._own_client:
            await self._client.aclose()

    def _redacted(self, text: str) -> str:
        """Strip the API key and URL query strings from logs/exceptions."""
        keys = (
            self._settings.helius_api_key,
            self._settings.alchemy_api_key,
            os.environ.get("ANKR_API_KEY", ""),
        )
        for key in keys:
            if key:
                text = text.replace(key, "***")
        return re.sub(r"(https?://[^\s\"']+)\?[^\s\"']*", r"\1?***", text)

    def _host(self, url: str) -> str:
        """Extract host for logging (no key, no path)."""
        try:
            from urllib.parse import urlparse
            return urlparse(url).netloc
        except (ValueError, TypeError):
            return url

    async def _rpc(self, method: str, params: list[Any]) -> Any:
        payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        errors: list[dict[str, Any]] = []
        start_total = time.monotonic()

        async def try_endpoint(endpoint: str) -> Any | None:
            async with self._semaphore:
                if self._cb.is_open(endpoint):
                    errors.append({"host": self._host(endpoint), "error": "circuit_open"})
                    return None

                for attempt in range(RPC_ATTEMPTS_PER_ENDPOINT):
                    if time.monotonic() - start_total >= RPC_TOTAL_BUDGET_S:
                        errors.append({"host": self._host(endpoint), "error": "total_budget_exceeded"})
                        return None

                    t0 = time.monotonic()
                    try:
                        resp = await self._client.post(endpoint, json=payload)
                        latency_ms = int((time.monotonic() - t0) * 1000)
                        resp.raise_for_status()
                        data = resp.json()
                        if "error" in data:
                            err = data["error"]
                            code = err.get("code") if isinstance(err, dict) else None
                            errors.append({"host": self._host(endpoint), "status": resp.status_code, "latency_ms": latency_ms, "rpc_code": code, "message": str(err)[:200]})
                            if code in CB_TRIGGER_CODES:
                                self._cb.trip(endpoint)
                            raise httpx.HTTPError(f"RPC error: {err}")
                        self._cb.record_success(endpoint)
                        return data["result"]
                    except CB_TRIGGER_EXCEPTIONS as exc:
                        latency_ms = int((time.monotonic() - t0) * 1000)
                        errors.append({"host": self._host(endpoint), "status": "timeout/connect", "latency_ms": latency_ms, "error": type(exc).__name__})
                        self._cb.trip(endpoint)
                    except (httpx.HTTPError, ValueError) as exc:
                        latency_ms = int((time.monotonic() - t0) * 1000)
                        status = getattr(exc, "response", None)
                        status_code = status.status_code if status is not None else "error"
                        # HTTP 403/429 (raise_for_status path) must trip the
                        # breaker too — previously only RPC error codes did.
                        if status_code in CB_TRIGGER_CODES:
                            self._cb.trip(endpoint)
                        errors.append({"host": self._host(endpoint), "status": status_code, "latency_ms": latency_ms, "error": str(exc)[:200]})
                    if attempt + 1 < RPC_ATTEMPTS_PER_ENDPOINT:
                        await asyncio.sleep(RPC_BACKOFF_BASE_S * (2**attempt))
                return None

        # Try endpoints sequentially but with concurrency limit
        for endpoint in self._endpoints:
            if time.monotonic() - start_total >= RPC_TOTAL_BUDGET_S:
                errors.append({"host": self._host(endpoint), "error": "total_budget_exceeded"})
                break
            result = await try_endpoint(endpoint)
            if result is not None:
                return result

        # All endpoints exhausted — aggregate error with full detail
        detail = self._redacted(str(errors))
        raise httpx.HTTPError(
            f"RPC unavailable after {len(self._endpoints)} endpoint(s): {detail} "
            f"(primary={self._redacted(self._base_url)})"
        ) from None

    async def get_largest_accounts(self, mint: str) -> list[HolderInfo]:
        """Fetch top token accounts via getTokenLargestAccounts."""
        result = await self._rpc("getTokenLargestAccounts", [mint])
        holders: list[HolderInfo] = []
        for item in result.get("value", []):
            address = item.get("address")
            amount_raw = item.get("amount")
            decimals = item.get("decimals", 0)
            if not address or amount_raw is None:
                continue
            amount = Decimal(str(amount_raw))
            ui_amount = amount / (Decimal(10) ** decimals) if decimals > 0 else amount
            holders.append(
                HolderInfo(
                    address=address,
                    amount=amount,
                    decimals=decimals,
                    ui_amount=ui_amount,
                )
            )
        return holders

    async def get_multiple_accounts(self, addresses: list[str]) -> list[AccountInfo]:
        """Fetch account info for classification via getMultipleAccounts."""
        if not addresses:
            return []
        # Helius supports up to 100 accounts per call
        accounts: list[AccountInfo] = []
        for i in range(0, len(addresses), 100):
            batch = addresses[i : i + 100]
            result = await self._rpc("getMultipleAccounts", [batch, {"encoding": "base64"}])
            for idx, item in enumerate(result.get("value", [])):
                addr = batch[idx]
                if item is None:
                    accounts.append(
                        AccountInfo(
                            address=addr,
                            owner="",
                            lamports=0,
                            data=None,
                            executable=False,
                            rent_epoch=None,
                        )
                    )
                    continue
                data_b64 = item.get("data", [None, "base64"])[0]
                data_bytes = None
                if data_b64:
                    data_bytes = base64.b64decode(data_b64)
                accounts.append(
                    AccountInfo(
                        address=addr,
                        owner=item.get("owner", ""),
                        lamports=item.get("lamports", 0),
                        data=data_bytes,
                        executable=item.get("executable", False),
                        rent_epoch=item.get("rentEpoch"),
                    )
                )
        return accounts