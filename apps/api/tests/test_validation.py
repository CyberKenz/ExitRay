import pytest

from exitray.domain.validation import (
    MintValidationError,
    is_valid_solana_mint,
    validate_solana_mint,
)

USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8KGT8EzCDk31adj"


def test_valid_mint() -> None:
    assert validate_solana_mint(USDC_MINT) == USDC_MINT
    assert is_valid_solana_mint(USDC_MINT)


def test_valid_mint_with_whitespace() -> None:
    assert validate_solana_mint(f"  {USDC_MINT} ") == USDC_MINT


def test_evm_address_rejected_with_specific_code() -> None:
    with pytest.raises(MintValidationError) as exc:
        validate_solana_mint("0x1234567890abcdef1234567890abcdef12345678")
    assert exc.value.code == "EVM_NOT_SUPPORTED"


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "short",
        "0OIl-invalid-base58-chars-0000000000",
        "1" * 31,
        "z" * 44,
    ],
)
def test_invalid_mints(bad: str) -> None:
    assert not is_valid_solana_mint(bad)
    with pytest.raises(MintValidationError):
        validate_solana_mint(bad)
