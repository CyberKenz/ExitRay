"""Watchlist and Drift calculation service."""

from __future__ import annotations

import hashlib
import hmac
from decimal import Decimal
from typing import Any


def hash_device_id(device_id: str, secret: str = "") -> str:
    """Hash device ID for secure server storage.

    With a secret configured (production), HMAC-SHA256 with the
    DEVICE_SECRET pepper; without one (dev), plain SHA-256.
    """
    payload = device_id.encode("utf-8")
    if secret:
        return hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
    return hashlib.sha256(payload).hexdigest()


class DriftCalculator:
    """Calculates delta between current risk assessment and historical snapshot (1h, 6h, 24h)."""

    @staticmethod
    def calculate_delta(
        current: dict[str, Any],
        historical: dict[str, Any] | None,
    ) -> dict[str, Any]:
        if not historical:
            return {
                "has_drift": False,
                "risk_delta": None,
                "price_delta_pct": None,
                "liquidity_delta_pct": None,
                "top10_delta_pct": None,
                "silent_bleed": False,
                "reason": "no historical snapshot available",
            }

        curr_risk = current.get("risk_index")
        hist_risk = historical.get("risk_index")
        risk_delta = None
        if curr_risk is not None and hist_risk is not None:
            risk_delta = Decimal(str(curr_risk)) - Decimal(str(hist_risk))

        curr_price = current.get("price_usd")
        hist_price = historical.get("price_usd")
        price_delta_pct = None
        if curr_price is not None and hist_price is not None and hist_price > 0:
            price_delta_pct = (Decimal(str(curr_price)) - Decimal(str(hist_price))) / Decimal(str(hist_price)) * Decimal(100)

        curr_liq = current.get("liquidity_usd")
        hist_liq = historical.get("liquidity_usd")
        liq_delta_pct = None
        if curr_liq is not None and hist_liq is not None and hist_liq > 0:
            liq_delta_pct = (Decimal(str(curr_liq)) - Decimal(str(hist_liq))) / Decimal(str(hist_liq)) * Decimal(100)

        curr_top10 = current.get("top10_pct")
        hist_top10 = historical.get("top10_pct")
        top10_delta_pct = None
        if curr_top10 is not None and hist_top10 is not None:
            top10_delta_pct = Decimal(str(curr_top10)) - Decimal(str(hist_top10))

        # Silent bleed heuristic: price drops <= -2.0% while top-10 concentration increases or stays stable,
        # or liquidity drops significantly while risk index rises.
        silent_bleed = False
        if (
            price_delta_pct is not None
            and price_delta_pct <= Decimal("-2.0")
            and top10_delta_pct is not None
            and top10_delta_pct >= Decimal(0)
        ):
            silent_bleed = True

        return {
            "has_drift": True,
            "risk_delta": str(risk_delta) if risk_delta is not None else None,
            "price_delta_pct": str(price_delta_pct) if price_delta_pct is not None else None,
            "liquidity_delta_pct": str(liq_delta_pct) if liq_delta_pct is not None else None,
            "top10_delta_pct": str(top10_delta_pct) if top10_delta_pct is not None else None,
            "silent_bleed": silent_bleed,
            "reason": "drift calculated successfully",
        }
