"""Real-transaction AMM backtest (gate: docs/testing.md "Backtest Akurasi AMM").

For each Raydium CPMM pool: fetch recent signatures via Helius RPC, parse
sell transactions from token-balance deltas, reconstruct pre-trade reserves,
simulate with the production domain simulator, and compare predicted vs
realized average execution impact. Gate: median absolute error <= 2pp for
sells <= 10% of base depth.

Usage (key from env, never printed):
    set -a; source ../../.env.local; set +a
    python scripts/backtest_amm.py --pool <POOL> --base-mint <MINT> --quote-mint <MINT> [--fee-bps 25] [--limit 100]

Fee assumption: Raydium CPMM default 0.25% (25 bps) unless overridden.
This is a research harness, not part of the API runtime.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
from decimal import Decimal
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from exitray.domain.amm import PoolState, _simulate_sell  # noqa: E402


def rpc(client: httpx.Client, url: str, method: str, params: list) -> dict:
    resp = client.post(url, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
    resp.raise_for_status()
    body = resp.json()
    if "error" in body:
        raise RuntimeError(f"RPC error for {method}: {body['error']}")
    return body["result"]


def balance_map(entries: list[dict]) -> dict[tuple[int, str], Decimal]:
    out: dict[tuple[int, str], Decimal] = {}
    for e in entries or []:
        amount = Decimal(str(e["uiTokenAmount"]["amount"]))
        out[(e["accountIndex"], e["mint"])] = amount
    return out


def owner_map(entries: list[dict]) -> dict[tuple[int, str], str]:
    out: dict[tuple[int, str], str] = {}
    for e in entries or []:
        if e.get("owner"):
            out[(e["accountIndex"], e["mint"])] = e["owner"]
    return out


def extract_sell(tx: dict, base_mint: str, quote_mint: str) -> dict | None:
    """Return one clean sell sample or None if the tx is not a simple sell.

    Direction discriminator (verified on live txs 2026-12-09): the trader is
    a signer; pool vaults are owned by a non-signer authority. A sell is:
    trader base delta < 0 and trader quote delta > 0, vault opposite.
    Buys are symmetric and must be rejected here.
    """
    meta = tx.get("meta") or {}
    if meta.get("err"):
        return None
    pre = balance_map(meta.get("preTokenBalances") or [])
    post = balance_map(meta.get("postTokenBalances") or [])
    owners = owner_map(meta.get("preTokenBalances") or []) | owner_map(
        meta.get("postTokenBalances") or []
    )
    message = (tx.get("transaction") or {}).get("message") or {}
    account_keys = message.get("accountKeys") or []
    # jsonParsed: keys are {pubkey, signer, writable} objects (header absent);
    # legacy encoding: plain strings + header.numRequiredSignatures.
    signers: set[str] = set()
    for k in account_keys:
        if isinstance(k, dict):
            if k.get("signer") and k.get("pubkey"):
                signers.add(k["pubkey"])
        elif isinstance(k, str):
            signers.add(k)
    if not any(isinstance(k, dict) for k in account_keys):
        num_signers = (message.get("header") or {}).get("numRequiredSignatures", 0)
        signers = set(account_keys[:num_signers])

    # Net delta per (owner, mint).
    by_owner: dict[tuple[str, str], Decimal] = {}
    for (idx, mint), post_amt in post.items():
        owner = owners.get((idx, mint))
        if owner is None:
            continue
        by_owner[(owner, mint)] = by_owner.get((owner, mint), Decimal(0)) + (
            post_amt - pre.get((idx, mint), Decimal(0))
        )
    for (idx, mint), pre_amt in pre.items():
        if (idx, mint) in post:
            continue
        owner = owners.get((idx, mint))
        if owner is None:
            continue
        by_owner[(owner, mint)] = by_owner.get((owner, mint), Decimal(0)) - pre_amt

    traders = [
        owner
        for (owner, mint), d in by_owner.items()
        if mint == base_mint and d != 0 and owner in signers
    ]
    if len(traders) != 1:
        return None
    trader = traders[0]
    trader_base = by_owner.get((trader, base_mint), Decimal(0))
    trader_quote = by_owner.get((trader, quote_mint), Decimal(0))
    if trader_base >= 0 or trader_quote <= 0:
        return None  # buy or non-sell
    dx = -trader_base
    dy = trader_quote

    # Vault: non-signer owner receiving base and paying quote.
    vaults = [
        owner
        for (owner, mint), d in by_owner.items()
        if mint == base_mint and d == dx and owner not in signers
    ]
    if len(vaults) != 1:
        return None
    vault_owner = vaults[0]
    if by_owner.get((vault_owner, quote_mint), Decimal(0)) != -dy:
        return None

    def vault_pre(mint: str) -> Decimal | None:
        for (idx, m), owner in owners.items():
            if m == mint and owner == vault_owner and (idx, mint) in pre:
                return pre[(idx, mint)]
        return None

    x_pre = vault_pre(base_mint)
    y_pre = vault_pre(quote_mint)
    if x_pre is None or y_pre is None or x_pre <= 0 or y_pre <= 0:
        return None
    return {"dx": dx, "dy": dy, "x_pre": x_pre, "y_pre": y_pre, "sig": tx.get("transaction", {}).get("signatures", ["?"])[0]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pool", required=True)
    ap.add_argument("--base-mint", required=True)
    ap.add_argument("--quote-mint", required=True)
    ap.add_argument("--fee-bps", type=int, default=25)
    ap.add_argument("--limit", type=int, default=100)
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    rpc_url = os.environ.get("SOLANA_RPC_URL") or ""
    api_key = os.environ.get("HELIUS_API_KEY") or ""
    if "api-key=" not in rpc_url and api_key:
        rpc_url = f"https://mainnet.helius-rpc.com/?api-key={api_key}"
    if not rpc_url:
        print("ERROR: SOLANA_RPC_URL or HELIUS_API_KEY env required", file=sys.stderr)
        return 2

    fee = Decimal(args.fee_bps) / Decimal(10000)
    samples: list[dict] = []
    with httpx.Client(timeout=30.0) as client:
        sigs = rpc(client, rpc_url, "getSignaturesForAddress", [args.pool, {"limit": args.limit}])
        for sig in sigs:
            try:
                tx = rpc(
                    client,
                    rpc_url,
                    "getTransaction",
                    [sig["signature"], {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 1}],
                )
            except (RuntimeError, httpx.HTTPError):
                continue
            if not tx:
                continue
            sell = extract_sell(tx, args.base_mint, args.quote_mint)
            if sell is None:
                continue
            dx, dy, x_pre, y_pre = sell["dx"], sell["dy"], sell["x_pre"], sell["y_pre"]
            if dx > x_pre * Decimal("0.10"):
                continue  # gate scope: sells <= 10% of base depth
            state = PoolState(x=x_pre, y=y_pre, fee=fee)
            pred_dy, _, _, pred_avg_impact, saturated = _simulate_sell(state, dx)
            if saturated or pred_dy <= 0:
                continue
            p0 = y_pre / x_pre
            real_avg_impact = ((dy / dx) / p0 - Decimal(1)) * Decimal(100)
            err_pp = abs(pred_avg_impact - real_avg_impact)
            samples.append(
                {
                    "sig": sell["sig"],
                    "dx": str(dx),
                    "dy": str(dy),
                    "pred_dy": str(pred_dy),
                    "depth_frac": str(dx / x_pre),
                    "pred_avg_impact_pct": str(pred_avg_impact),
                    "real_avg_impact_pct": str(real_avg_impact),
                    "abs_error_pp": str(err_pp),
                }
            )

    errors = sorted(float(s["abs_error_pp"]) for s in samples)
    median_err = statistics.median(errors) if errors else None
    report = {
        "pool": args.pool,
        "fee_bps": args.fee_bps,
        "n_samples_le_10pct_depth": len(samples),
        "median_abs_error_pp": median_err,
        "gate_le_2pp": (median_err is not None and median_err <= 2.0 and len(samples) >= 30),
        "samples": samples,
    }
    text = json.dumps(report, indent=1)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "samples"}, indent=1))
    return 0 if report["gate_le_2pp"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
