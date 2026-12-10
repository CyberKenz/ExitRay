"""Tests for drift and watchlist application logic."""

from decimal import Decimal

from exitray.application.drift import DriftCalculator, hash_device_id


def test_hash_device_id():
    h1 = hash_device_id("device-123")
    h2 = hash_device_id("device-123")
    h3 = hash_device_id("device-456")
    assert h1 == h2
    assert h1 != h3
    assert len(h1) == 64


def test_hash_device_id_with_pepper():
    plain = hash_device_id("device-123")
    peppered = hash_device_id("device-123", "s3cret-pepper")
    assert peppered != plain
    assert len(peppered) == 64
    assert peppered == hash_device_id("device-123", "s3cret-pepper")


def test_drift_calculator_no_historical():
    res = DriftCalculator.calculate_delta({"risk_index": 50}, None)
    assert res["has_drift"] is False
    assert res["silent_bleed"] is False


def test_drift_calculator_silent_bleed():
    current = {
        "risk_index": 70,
        "price_usd": 0.009,
        "liquidity_usd": 50000,
        "top10_pct": 35.0,
    }
    historical = {
        "risk_index": 50,
        "price_usd": 0.010,  # -10% price drop
        "liquidity_usd": 55000,
        "top10_pct": 30.0,   # concentration increased
    }
    res = DriftCalculator.calculate_delta(current, historical)
    assert res["has_drift"] is True
    assert res["silent_bleed"] is True
    assert Decimal(str(res["price_delta_pct"])) < Decimal("-2.0")
    assert Decimal(str(res["top10_delta_pct"])) > Decimal(0)
