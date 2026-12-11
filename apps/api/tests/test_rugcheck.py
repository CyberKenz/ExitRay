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


def test_parse_report_top_holders() -> None:
    sec = parse_report({
        "token": {"mintAuthority": None, "freezeAuthority": None},
        "totalHolders": 638,
        "topHolders": [
            {"address": "TokenAcct111", "amount": 1000, "decimals": 6,
             "pct": 93.4, "uiAmount": 0.001, "owner": "Wallet111", "insider": False},
            {"address": "BadRow"},  # missing amount -> skipped
            "not-a-dict",
        ],
    })
    assert sec.total_holders == 638
    assert len(sec.top_holders) == 1
    top = sec.top_holders[0]
    assert top.address == "TokenAcct111"
    assert top.amount == Decimal(1000)
    assert top.decimals == 6
    assert top.owner == "Wallet111"


def test_merge_security() -> None:
    merged = merge_security(
        parse_report({"token": {"mintAuthority": None, "freezeAuthority": None}}),
        parse_summary({"lpLockedPct": 100}),
    )
    assert merged.mint_authority_present is False
    assert merged.lp_pct_locked == Decimal(100)
    assert merged.lp_status == "locked"
