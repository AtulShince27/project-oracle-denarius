"""The run log: one Parquet row per job and dataset under runs/ (kept forever)."""

import io
from dataclasses import asdict, dataclass
from datetime import datetime

import pyarrow as pa
import pyarrow.parquet as pq

from quant.constants.log_events import LogEvent, LogField
from quant.lake.constants import Prefix
from quant.lake.storage import R2Storage
from quant.logs import get_logger


@dataclass(frozen=True)
class RunRecord:
    run_id: str
    job: str
    dataset: str
    started_at: datetime
    finished_at: datetime
    rows_in: int
    rows_out: int
    checks_failed: int
    outcome: str


def run_key(run: RunRecord) -> str:
    return f"{Prefix.RUNS}date={run.started_at.date().isoformat()}/{run.run_id}-{run.dataset}.parquet"


def record_run(storage: R2Storage, run: RunRecord) -> str:
    buffer = io.BytesIO()
    pq.write_table(pa.Table.from_pylist([asdict(run)]), buffer)
    key = run_key(run)
    storage.put_bytes(key, buffer.getvalue(), overwrite=False)  # the run log is append-only
    get_logger().info(
        LogEvent.LAKE_RUN_RECORDED,
        msg=f"Run {run.run_id} recorded for {run.dataset}: {run.outcome}",
        **{LogField.KEY: key, LogField.ROWS: run.rows_out, LogField.OUTCOME: run.outcome},
    )
    return key
