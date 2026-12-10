"""Load test: 100 concurrent requests through the real ASGI application.

This exercises the FastAPI/middleware/event-loop path with the real app object.
It does not exercise provider latency or RPC rate limits (those need a staging
run with live keys), so this result must not be quoted as scan capacity.
"""

import asyncio
import time

import httpx

from exitray.api.main import app

REQUESTS = 100


async def _drive(n: int) -> tuple[list[httpx.Response], float]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        start = time.perf_counter()
        responses = await asyncio.gather(*(client.get("/v1/health") for _ in range(n)))
        return responses, time.perf_counter() - start


def test_load_100_concurrent():
    """100 concurrent requests must all succeed inside the latency budget."""
    responses, elapsed = asyncio.run(_drive(REQUESTS))

    assert len(responses) == REQUESTS
    assert all(r.status_code == 200 for r in responses), sorted({r.status_code for r in responses})
    assert all(r.json().get("status") == "ok" for r in responses)
    assert elapsed < 5.0, f"Load test too slow: {elapsed:.2f}s"

    print(f"Load test passed: {REQUESTS} concurrent ASGI requests in {elapsed:.2f}s")
