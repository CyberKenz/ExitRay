from exitray.worker.scheduler import parse_mints


def test_parse_mints_basic() -> None:
    assert parse_mints("AAA,BBB") == ["AAA", "BBB"]


def test_parse_mints_trims_dedupes_drops_empty() -> None:
    assert parse_mints(" AAA ,,BBB,AAA ,") == ["AAA", "BBB"]


def test_parse_mints_empty() -> None:
    assert parse_mints("") == []
    assert parse_mints(" , ,") == []
