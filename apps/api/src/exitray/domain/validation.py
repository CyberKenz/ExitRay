"""Solana mint validation (pure, no I/O).

Rules (docs/security-compliance.md):
1. Trim; empty -> INVALID_MINT.
2. Prefix "0x" -> EVM_NOT_SUPPORTED (khusus, bukan INVALID_MINT generik).
3. Base58 alphabet, 32-44 chars.
4. Base58-decode must be exactly 32 bytes.
On-chain mint-existence check happens in application layer (cached), not here.
"""

from __future__ import annotations

BASE58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_BASE58_INDEX = {ch: i for i, ch in enumerate(BASE58_ALPHABET)}


class MintValidationError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def base58_decode(value: str) -> bytes:
    """Decode Base58 string to bytes. Raises MintValidationError on bad chars."""
    num = 0
    for ch in value:
        idx = _BASE58_INDEX.get(ch)
        if idx is None:
            raise MintValidationError("INVALID_MINT", f"Invalid Base58 character: {ch!r}")
        num = num * 58 + idx
    # Leading '1's encode leading zero bytes.
    leading_zeros = len(value) - len(value.lstrip("1"))
    body = num.to_bytes((num.bit_length() + 7) // 8, "big") if num > 0 else b""
    return b"\x00" * leading_zeros + body


def validate_solana_mint(value: str) -> str:
    """Return stripped mint if valid, else raise MintValidationError."""
    mint = value.strip()
    if not mint:
        raise MintValidationError("INVALID_MINT", "Mint address is empty")
    if mint.startswith("0x"):
        raise MintValidationError(
            "EVM_NOT_SUPPORTED", "EVM addresses are not supported in /v1"
        )
    if not (32 <= len(mint) <= 44):
        raise MintValidationError(
            "INVALID_MINT", "Solana mint must be 32-44 Base58 characters"
        )
    decoded = base58_decode(mint)
    if len(decoded) != 32:
        raise MintValidationError(
            "INVALID_MINT", f"Solana mint must decode to 32 bytes, got {len(decoded)}"
        )
    return mint


def is_valid_solana_mint(value: str) -> bool:
    try:
        validate_solana_mint(value)
    except MintValidationError:
        return False
    return True


# --- EVM address validation (ADR-0007) --------------------------------------
# Keccak-256 implemented in pure Python: stdlib hashlib.sha3_256 is NIST
# SHA-3 (different padding), NOT Keccak. Domain layer may only import stdlib.

_KECCAK_RC = (
    0x0000000000000001, 0x0000000000008082, 0x800000000000808A,
    0x8000000080008000, 0x000000000000808B, 0x0000000080000001,
    0x8000000080008081, 0x8000000000008009, 0x000000000000008A,
    0x0000000000000088, 0x0000000080008009, 0x000000008000000A,
    0x000000008000808B, 0x800000000000008B, 0x8000000000008089,
    0x8000000000008003, 0x8000000000008002, 0x8000000000000080,
    0x000000000000800A, 0x800000008000000A, 0x8000000080008081,
    0x8000000000008080, 0x0000000080000001, 0x8000000080008008,
)
_KECCAK_ROT = (
    (0, 36, 3, 41, 18),
    (1, 44, 10, 45, 2),
    (62, 6, 43, 15, 61),
    (28, 55, 25, 21, 56),
    (27, 20, 39, 8, 14),
)
_MASK64 = (1 << 64) - 1


def _rol64(x: int, n: int) -> int:
    return ((x << n) | (x >> (64 - n))) & _MASK64 if n else x


def _keccak_f1600(state: list[int]) -> None:
    for rc in _KECCAK_RC:
        c = [state[x] ^ state[x + 5] ^ state[x + 10] ^ state[x + 15] ^ state[x + 20] for x in range(5)]
        d = [c[(x - 1) % 5] ^ _rol64(c[(x + 1) % 5], 1) for x in range(5)]
        for x in range(5):
            for y in range(5):
                state[x + 5 * y] ^= d[x]
        b = [0] * 25
        for x in range(5):
            for y in range(5):
                b[y + 5 * ((2 * x + 3 * y) % 5)] = _rol64(state[x + 5 * y], _KECCAK_ROT[x][y])
        for x in range(5):
            for y in range(5):
                state[x + 5 * y] = b[x + 5 * y] ^ ((~b[(x + 1) % 5 + 5 * y]) & b[(x + 2) % 5 + 5 * y])
        state[0] ^= rc


def keccak256(data: bytes) -> bytes:
    """Keccak-256 digest (rate 1088, suffix 01 — pre-NIST padding)."""
    rate = 136  # bytes (1088 bits)
    state = [0] * 25
    padded = bytearray(data)
    padded.append(0x01)
    while len(padded) % rate != rate - 1:
        padded.append(0x00)
    padded.append(0x80)
    for off in range(0, len(padded), rate):
        block = padded[off : off + rate]
        for i in range(rate // 8):
            state[i] ^= int.from_bytes(block[i * 8 : (i + 1) * 8], "little")
        _keccak_f1600(state)
    out = bytearray()
    while len(out) < 32:
        for i in range(rate // 8):
            out += state[i].to_bytes(8, "little")
        if len(out) >= 32:
            break
        _keccak_f1600(state)
    return bytes(out[:32])


_HEX_DIGITS = set("0123456789abcdefABCDEF")


def validate_evm_address(value: str) -> str:
    """Return lowercase-normalized EVM address if valid, else raise.

    Rules: trim; must be 0x + 40 hex chars. Mixed-case input must satisfy
    the EIP-55 checksum; all-lower/all-upper accepted as-is.
    """
    addr = value.strip()
    if not addr.startswith(("0x", "0X")):
        raise MintValidationError(
            "INVALID_EVM_ADDRESS", "EVM address must start with 0x"
        )
    body = addr[2:]
    if len(body) != 40 or any(ch not in _HEX_DIGITS for ch in body):
        raise MintValidationError(
            "INVALID_EVM_ADDRESS", "EVM address must be 0x followed by 40 hex characters"
        )
    if body != body.lower() and body != body.upper():
        digest = keccak256(body.lower().encode("ascii")).hex()
        for i, ch in enumerate(body):
            if ch.isalpha() and (int(digest[i], 16) >= 8) != ch.isupper():
                raise MintValidationError(
                    "INVALID_EVM_ADDRESS", "EVM address checksum (EIP-55) mismatch"
                )
    return "0x" + body.lower()


def is_evm_address(value: str) -> bool:
    return value.strip().lower().startswith("0x")
