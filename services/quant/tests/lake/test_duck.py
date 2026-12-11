import pytest

from quant.lake.duck import lake_url, r2_secret_sql


def test_secret_sql_uses_duckdb_r2_type_and_escapes_quotes() -> None:
    sql = r2_secret_sql("id", "se'cret", "acct")
    assert "TYPE r2" in sql
    assert "KEY_ID 'id'" in sql
    assert "SECRET 'se''cret'" in sql
    assert "ACCOUNT_ID 'acct'" in sql


def test_lake_urls_use_the_r2_scheme() -> None:
    assert lake_url("bucket", "research/prices/x.parquet") == "r2://bucket/research/prices/x.parquet"


class FakeConnection:
    def __init__(self) -> None:
        self.statements: list[str] = []

    def execute(self, sql: str) -> "FakeConnection":
        self.statements.append(sql)
        return self


def test_connect_loads_httpfs_and_uses_the_requested_key(monkeypatch: "pytest.MonkeyPatch") -> None:
    import duckdb
    from pydantic import SecretStr

    from quant.lake import duck
    from quant.lake.settings import Access, LakeSettings

    fake = FakeConnection()
    monkeypatch.setattr(duckdb, "connect", lambda: fake)
    settings = LakeSettings(
        r2_account_id="acct",
        r2_bucket="b",
        r2_read_access_key_id="read-id",
        r2_read_secret_access_key=SecretStr("read-secret"),
        _env_file=None,
    )
    assert duck.connect(settings, Access.READ) is fake
    assert fake.statements[:2] == ["INSTALL httpfs", "LOAD httpfs"]
    assert "KEY_ID 'read-id'" in fake.statements[2]


def test_duckdb_setup_errors_map_to_the_catalogue(monkeypatch: pytest.MonkeyPatch) -> None:
    import duckdb
    from pydantic import SecretStr

    from quant.constants.errors import ErrorCode
    from quant.errors import AppError
    from quant.lake import duck
    from quant.lake.settings import Access, LakeSettings

    class Failing(FakeConnection):
        def execute(self, sql: str) -> "FakeConnection":
            raise duckdb.IOException("could not download httpfs")

    monkeypatch.setattr(duckdb, "connect", lambda: Failing())
    settings = LakeSettings(
        r2_account_id="a",
        r2_bucket="b",
        r2_read_access_key_id="i",
        r2_read_secret_access_key=SecretStr("s"),
        _env_file=None,
    )
    with pytest.raises(AppError) as info:
        duck.connect(settings, Access.READ)
    assert info.value.code is ErrorCode.LAKE_UNAVAILABLE
