"""Helius adapter for deep scan (getTokenLargestAccounts, getMultipleAccounts)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Self

import httpx

from exitray.config import Settings
from exitray.ports.deep import (
    AccountInfo,
    DeepScanProvider,
    HolderInfo,
)


class HeliusDeepScanAdapter(DeepScanProvider):
    """Helius RPC adapter for deep scan data."""

    def __init__(self, settings: Settings, client: httpx.AsyncClient | None = None) -> None:
        self._settings = settings
        self._client = client or httpx.AsyncClient(timeout=30.0)
        self._own_client = client is None
        self._base_url = f"https://mainnet.helius-rpc.com/?api-key={settings.helius_api_key}"

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *args: object) -> None:
        if self._own_client:
            await self._client.aclose()

    def _redacted(self, text: str) -> str:
        """Strip the API key from any text bound for logs/exceptions."""
        key = self._settings.helius_api_key
        return text.replace(key, "***") if key else text

    async def _rpc(self, method: str, params: list[Any]) -> Any:
        payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        try:
            resp = await self._client.post(self._base_url, json=payload)
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            # httpx errors embed the request URL, which contains the key.
            raise httpx.HTTPError(self._redacted(str(exc))) from None
        data = resp.json()
        if "error" in data:
            raise httpx.HTTPError(self._redacted(f"RPC error: {data['error']}"))
        return data["result"]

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
                    import base64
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