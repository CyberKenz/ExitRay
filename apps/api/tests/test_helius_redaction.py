"""M-08: API keys must never appear in raised exceptions/logs."""

import httpx
import pytest

from exitray.adapters.helius import HeliusDeepScanAdapter
from exitray.config import Settings

HELIUS_SECRET = "testkey1234567890secret"  # noqa: FLY002 - dummy value
ALCHEMY_SECRET = "alchemykey987654321"  # noqa: FLY002 - dummy value


class _FailingClient:
    async def post(self, url: str, json: object = None) -> httpx.Response:
        # Transport errors embed the request URL (with api-key) in text.
        raise httpx.HTTPError(f"Connect failed for {url}")

    async def aclose(self) -> None:
        pass


@pytest.mark.asyncio
async def test_helius_error_redacts_api_key() -> None:
    adapter = HeliusDeepScanAdapter(
        Settings(helius_api_key=HELIUS_SECRET), client=_FailingClient()  # type: ignore[arg-type]
    )
    with pytest.raises(httpx.HTTPError) as excinfo:
        await adapter._rpc("getTokenLargestAccounts", ["mint"])
    assert HELIUS_SECRET not in str(excinfo.value)
    assert "***" in str(excinfo.value)


@pytest.mark.asyncio
async def test_alchemy_error_redacts_api_key() -> None:
    adapter = HeliusDeepScanAdapter(
        Settings(alchemy_api_key=ALCHEMY_SECRET), client=_FailingClient()  # type: ignore[arg-type]
    )
    with pytest.raises(httpx.HTTPError) as excinfo:
        await adapter._rpc("getTokenLargestAccounts", ["mint"])
    assert ALCHEMY_SECRET not in str(excinfo.value)
    assert "***" in str(excinfo.value)
