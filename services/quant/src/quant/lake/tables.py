"""Small Parquet tables of dataclass rows, to and from the lake."""

import io
from collections.abc import Sequence
from dataclasses import asdict
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from quant.lake.storage import R2Storage


def schema_of(**columns: pa.DataType) -> pa.Schema:
    fields: list[pa.Field[Any]] = [pa.field(name, kind) for name, kind in columns.items()]
    return pa.schema(fields)


def to_parquet(rows: Sequence[object], schema: pa.Schema) -> bytes:
    """`rows` (dataclass instances whose fields match `schema`) as one Parquet file."""
    buffer = io.BytesIO()
    records = [asdict(row) for row in rows]  # type: ignore[call-overload]  # rows are dataclass instances
    pq.write_table(pa.Table.from_pylist(records, schema=schema), buffer)
    return buffer.getvalue()


def read_rows(store: R2Storage, key: str) -> list[dict[str, Any]]:
    return pq.read_table(io.BytesIO(store.get_bytes(key))).to_pylist()
