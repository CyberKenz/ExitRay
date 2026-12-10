from decimal import Decimal

from exitray.adapters.rugcheck import merge_security, parse_report, parse_summary


def test_parse_report_authorities() -> None:
    sec = parse_report(
        {"token": {"mintAuthority": None, "freezeAuthority": "SomeAuthority111"}}
    )
    assert sec.mint_authority_present is False
    assert sec.freeze_authority_present is True


def test_parse_report_missing_token_unknown() -> None:
    sec = parse_report({})
    assert sec.mint_authority_present is None
    assert sec.freeze_authority_present is None


def test_parse_summary_lp_pct() -> None:
    sec = parse_summary({"lpLockedPct": 95.5})
    assert sec.lp_pct_locked == Decimal("95.5")
    assert sec.lp_status == "locked"
    assert parse_summary({"lpLockedPct": 0}).lp_status == "unlocked"
    assert parse_summary({}).lp_status == "unknown"


def test_merge_security() -> None:
    merged = merge_security(
        parse_report({"token": {"mintAuthority": None, "freezeAuthority": None}}),
        parse_summary({"lpLockedPct": 100}),
    )
    assert merged.mint_authority_present is False
    assert merged.lp_pct_locked == Decimal(100)
    assert merged.lp_status == "locked"
