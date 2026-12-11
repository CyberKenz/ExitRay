"""Deep-scan RPC adapter: Helius when configured, public RPC as fallback.

Budget rules (AGENTS.md): Helius is the scarce resource. Requests use a short
per-call timeout, retry at most twice per endpoint with exponential backoff,
and fall back to public Solana RPC endpoints when Helius is missing, disabled
(USE_PUBLIC_RPC=true), or failing. Any error bound for logs/exceptions is
redacted so the API key can never leak.
"""

from __future__ import annotations

import asyncio
import base64
import os
import re
from decimal import Decimal
from typing import Any, Self

import httpx

from exitray.config import Settings
from exitray.ports.deep import (
    AccountInfo,
    DeepScanProvider,
    HolderInfo,
)

# Public fallbacks, tried in order after Helius (or alone when no key).
PUBLIC_RPC_ENDPOINTS: tuple[str, ...] = (
    "https://api.mainnet-beta.solana.com",
    "https://solana-rpc.publicnode.com",
    "https://rpc.ankr.com/solana",
)

# Per-request budget: the whole deep scan is additionally capped by the API.
RPC_TIMEOUT_S = 8.0
RPC_CONNECT_TIMEOUT_S = 5.0
RPC_ATTEMPTS_PER_ENDPOINT = 2
RPC_BACKOFF_BASE_S = 0.25


def _truthy(value: str | None) -> bool:
    return (value or "").strip().lower() in {"1", "true", "yes", "on"}


class HeliusDeepScanAdapter(DeepScanProvider):
    """Solana JSON-RPC adapter for deep scan data with public fallback."""

    def __init__(self, settings: Settings, client: httpx.AsyncClient | None = None) -> None:
        self._settings = settings
        self._client = client or httpx.AsyncClient(
            timeout=httpx.Timeout(RPC_TIMEOUT_S, connect=RPC_CONNECT_TIMEOUT_S)
        )
        self._own_client = client is None
        self._endpoints = self._build_endpoints()
        # First endpoint doubles as the redaction marker for error messages.
        self._base_url = self._endpoints[0]

    def _build_endpoints(self) -> list[str]:
        """Helius (if configured and enabled) → custom RPC → public fallbacks."""
        use_public = _truthy(os.environ.get("USE_PUBLIC_RPC"))
        endpoints: list[str] = []
        key = self._settings.helius_api_key
        if key and not use_public:
            endpoints.append(f"https://mainnet.helius-rpc.com/?api-key={key}")
        custom = os.environ.get("SOLANA_RPC_URL", "").strip()
        if custom:
            endpoints.append(custom)
        endpoints.extend(PUBLIC_RPC_ENDPOINTS)
        # Deduplicate while keeping priority order.
        seen: set[str] = set()
        ordered: list[str] = []
        for endpoint in endpoints:
            if endpoint not in seen:
                seen.add(endpoint)
                ordered.append(endpoint)
        return ordered or list(PUBLIC_RPC_ENDPOINTS)

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *args: object) -> None:
        if self._own_client:
            await self._client.aclose()

    def _redacted(self, text: str) -> str:
        """Strip the API key and URL query strings from logs/exceptions."""
        key = self._settings.helius_api_key
        if key:
            text = text.replace(key, "***")
        return re.sub(r"(https?://[^\s\"']+)\?[^\s\"']*", r"\1?***", text)

    async def _rpc(self, method: str, params: list[Any]) -> Any:
        payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        last_exc: Exception | None = None
        for endpoint in self._endpoints:
            for attempt in range(RPC_ATTEMPTS_PER_ENDPOINT):
                try:
                    resp = await self._client.post(endpoint, json=payload)
                    resp.raise_for_status()
                    data = resp.json()
                    if "error" in data:
                        raise httpx.HTTPError(f"RPC error: {data['error']}")
                    return data["result"]
                except (httpx.HTTPError, ValueError) as exc:
                    last_exc = exc
                    if attempt + 1 < RPC_ATTEMPTS_PER_ENDPOINT:
                        await asyncio.sleep(RPC_BACKOFF_BASE_S * (2**attempt))
        # Redacted detail + primary endpoint guarantees the key never leaks
        # and the failing source is identifiable.
        detail = self._redacted(str(last_exc or "RPC unavailable"))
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
