from exitray.worker.seed_known_addresses import SEED_ROWS

VALID_CATEGORIES = {"lp_vault", "burn", "cex_hot", "locker", "program", "dex"}


def test_seed_rows_valid() -> None:
    assert SEED_ROWS, "seed must not be empty"
    for address, category, _label, _source in SEED_ROWS:
        assert category in VALID_CATEGORIES
        assert 32 <= len(address) <= 44


def test_burn_address_seeded() -> None:
    addresses = {row[0] for row in SEED_ROWS}
    assert "1nc1nerator111111111111111111111111111111111" in addresses
