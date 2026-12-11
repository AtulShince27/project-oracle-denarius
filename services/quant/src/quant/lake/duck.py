"""DuckDB over R2, using DuckDB's R2 secret type (r2:// URLs)."""

import duckdb

from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake.settings import Access, LakeSettings

SECRET_NAME = "lake"


def _quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def r2_secret_sql(key_id: str, secret: str, account_id: str) -> str:
    return (
        f"CREATE OR REPLACE SECRET {SECRET_NAME} (TYPE r2, KEY_ID {_quote(key_id)}, "
        f"SECRET {_quote(secret)}, ACCOUNT_ID {_quote(account_id)})"
    )


def lake_url(bucket: str, key: str) -> str:
    return f"r2://{bucket}/{key}"


def connect(settings: LakeSettings, access: Access = Access.READ) -> duckdb.DuckDBPyConnection:
    """An in-memory DuckDB session that can read (or, for the job, write) the lake."""
    key_id, secret = settings.credentials(access)
    try:
        con = duckdb.connect()
        con.execute("INSTALL httpfs")  # a no-op once the extension is cached locally
        con.execute("LOAD httpfs")
        con.execute(r2_secret_sql(key_id, secret, settings.r2_account_id))
    except duckdb.Error as err:
        # The message names the failing statement; it never contains the secret's value.
        raise AppError(ErrorCode.LAKE_UNAVAILABLE, f"DuckDB could not set up R2 access: {type(err).__name__}") from err
    return con
