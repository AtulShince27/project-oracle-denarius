import io
from datetime import UTC, datetime

import pyarrow.parquet as pq

from quant.lake.runs import RunRecord, record_run
from quant.lake.storage import R2Storage


def test_a_run_is_stored_as_one_parquet_row_under_runs(storage: R2Storage) -> None:
    run = RunRecord(
        run_id="r-1",
        job="daily",
        dataset="nse_prices",
        started_at=datetime(2026, 12, 11, 2, 30, tzinfo=UTC),
        finished_at=datetime(2026, 12, 11, 2, 31, tzinfo=UTC),
        rows_in=10,
        rows_out=9,
        checks_failed=1,
        outcome="succeeded",
    )
    key = record_run(storage, run)
    assert key == "runs/date=2026-12-11/r-1-nse_prices.parquet"
    table = pq.read_table(io.BytesIO(storage.get_bytes(key)))
    assert table.num_rows == 1
    assert table.column("rows_out")[0].as_py() == 9
