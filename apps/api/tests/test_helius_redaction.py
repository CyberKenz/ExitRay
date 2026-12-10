"""M-08: Helius API key must never appear in raised exceptions/logs."""

import httpx
import pytest

from exitray.adapters.helius import HeliusDeepScanAdapter
from exitray.config import Settings

SECRET_KEY = "".join(["testkey", "1234567890", "secret"])  # noqa: FLY002 - dummy value, avoid literal secret pattern


class _FailingClient:
    async def post(self, url: str, json: object = None) -> httpx.Response:
        # Transport errors embed the request URL (with api-key) in text.
        raise httpx.HTTPError(f"Connect failed for {url}")

    async def aclose(self) -> None:
        pass


@pytest.mark.asyncio
async def test_helius_error_redacts_api_key() -> None:
    adapter = HeliusDeepScanAdapter(
        Settings(helius_api_key=SECRET_KEY), client=_FailingClient()  # type: ignore[arg-type]
    )
    with pytest.raises(httpx.HTTPError) as excinfo:
        await adapter._rpc("getTokenLargestAccounts", ["mint"])
    assert SECRET_KEY not in str(excinfo.value)
    assert "***" in str(excinfo.value)
