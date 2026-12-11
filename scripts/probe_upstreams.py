#!/usr/bin/env python3
"""Probe every external source in the scan path, separately.

Prints host only (never API keys), HTTP status, latency ms, and whether
the payload is usable. Exit 0 always (report tool); use --strict to exit
non-zero when a required source fails.

Usage:
  USE_PUBLIC_RPC=true HELIUS_API_KEY= python scripts/probe_upstreams.py
  python scripts/probe_upstreams.py --mint EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys
import time
from urllib.parse import urlparse

import httpx

USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"

RPC_ENDPOINTS: list[tuple[str, str]] = [
    ("solana-public", "https://api.mainnet-beta.solana.com"),
    ("publicnode", "https://solana-rpc.publicnode.com"),
    ("ankr-public", "https://public-api.ankr.com/solana"),
]


def host_of(url: str) -> str:
    return urlparse(url).netloc or url


def build_rpc_list() -> list[tuple[str, str]]:
    eps = list(RPC_ENDPOINTS)
    helius = os.environ.get("HELIUS_API_KEY", "").strip()
    alchemy = os.environ.get("ALCHEMY_API_KEY", "").strip()
    ankr = os.environ.get("ANKR_API_KEY", "").strip()
    use_public = os.environ.get("USE_PUBLIC_RPC", "").strip().lower() in {
        "1", "true", "yes", "on"
    }
    if helius and not use_public:
        eps.insert(0, ("helius", f"https://mainnet.helius-rpc.com/?api-key={helius}"))
    if alchemy and not use_public:
        eps.insert(1 if helius and not use_public else 0,
                   ("alchemy", f"https://solana-mainnet.g.alchemy.com/v2/{alchemy}"))
    if ankr:
        eps.append(("ankr-keyed", f"https://public-api.ankr.com/solana?api_key={ankr}"))
    custom = os.environ.get("SOLANA_RPC_ENDPOINTS", "").strip()
    if custom:
        for i, u in enumerate([x.strip() for x in custom.split(",") if x.strip()]):
            eps.append((f"env-{i}", u))
    return eps


async def probe_rpc(client: httpx.AsyncClient, name: str, url: str, mint: str) -> dict:
    out: dict = {"source": f"rpc:{name}", "host": host_of(url)}
    for method, params in (
        ("getTokenSupply", [mint]),
        ("getTokenLargestAccounts", [mint]),
    ):
        t0 = time.monotonic()
        try:
            r = await client.post(
                url, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
            )
            ms = int((time.monotonic() - t0) * 1000)
            body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
            err = body.get("error") if isinstance(body, dict) else None
            result = body.get("result") if isinstance(body, dict) else None
            usable = r.status_code == 200 and err is None and result is not None
            if method == "getTokenLargestAccounts" and usable:
                usable = bool(result.get("value"))
            out[method] = {"status": r.status_code, "ms": ms, "usable": usable,
                           "error": str(err)[:120] if err else None}
        except Exception as exc:  # noqa: BLE001 - probe tool: report, never crash
            ms = int((time.monotonic() - t0) * 1000)
            out[method] = {"status": type(exc).__name__, "ms": ms, "usable": False,
                           "error": str(exc)[:120]}
    return out


async def probe_http(client: httpx.AsyncClient, name: str, url: str) -> dict:
    t0 = time.monotonic()
    try:
        r = await client.get(url)
        ms = int((time.monotonic() - t0) * 1000)
        return {"source": name, "host": host_of(url), "status": r.status_code,
                "ms": ms, "usable": r.status_code == 200, "bytes": len(r.content)}
    except Exception as exc:  # noqa: BLE001 - probe tool: report, never crash
        ms = int((time.monotonic() - t0) * 1000)
        return {"source": name, "host": host_of(url), "status": type(exc).__name__,
                "ms": ms, "usable": False, "error": str(exc)[:120]}


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mint", default=USDC)
    ap.add_argument("--strict", action="store_true")
    args = ap.parse_args()
    timeout = httpx.Timeout(6.0, connect=3.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        tasks = [probe_rpc(client, n, u, args.mint) for n, u in build_rpc_list()]
        tasks.append(probe_http(
            client, "geckoterminal-pools",
            f"https://api.geckoterminal.com/api/v2/networks/solana/tokens/{args.mint}/pools"))
        tasks.append(probe_http(
            client, "rugcheck-report",
            f"https://api.rugcheck.xyz/v1/tokens/{args.mint}/report"))
        tasks.append(probe_http(
            client, "dexscreener-token",
            f"https://api.dexscreener.com/latest/dex/tokens/{args.mint}"))
        results = await asyncio.gather(*tasks)
    failed = 0
    for r in results:
        print(r)
        if "getTokenSupply" in r:
            if not (r["getTokenSupply"]["usable"] and r["getTokenLargestAccounts"]["usable"]):
                failed += 1
        elif not r.get("usable"):
            failed += 1
    print(f"SUMMARY usable_failures={failed} total={len(results)}")
    return 1 if (args.strict and failed) else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
