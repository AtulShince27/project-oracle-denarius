"""Keep the previous version of a rebuilt file under snapshots/<run>/, and only the last few runs (rule 9).

The R2 lifecycle rule deletes snapshots after 30 days; this keeps at most SNAPSHOTS_KEPT runs
before that, so a busy week of rebuilds cannot fill the bucket.
"""

from collections.abc import Iterator
from typing import Protocol

from quant.constants.errors import ErrorCode
from quant.constants.log_events import LogEvent, LogField
from quant.errors import AppError
from quant.lake.constants import SNAPSHOT_KEY_TEMPLATE, SNAPSHOTS_KEPT, Prefix
from quant.logs import get_logger

RUN_PART = 1  # snapshots/<run>/...: the run id is the second part of the key


class SnapshotStore(Protocol):
    def get_bytes(self, key: str) -> bytes: ...
    def put_bytes(self, key: str, data: bytes, *, overwrite: bool = True) -> None: ...
    def delete(self, key: str) -> None: ...
    def list_objects(self, prefix: str = "") -> Iterator[tuple[str, int]]: ...


def snapshot(store: SnapshotStore, key: str, run_id: str) -> str | None:
    """Copy the current `key` to snapshots/<run_id>/<key> before it is replaced; None if there is none yet."""
    try:
        data = store.get_bytes(key)
    except AppError as err:
        if err.code is ErrorCode.LAKE_NOT_FOUND:
            return None
        raise
    target = SNAPSHOT_KEY_TEMPLATE.format(run_id=run_id, key=key)
    store.put_bytes(target, data, overwrite=False)
    prune(store, keep=run_id)
    return target


def prune(store: SnapshotStore, *, keep: str | None = None) -> list[str]:
    """Delete every snapshot run except the newest SNAPSHOTS_KEPT and `keep` (the run being written).

    Run ids start with a UTC timestamp, so they sort by time.
    """
    keys = [key for key, _ in store.list_objects(Prefix.SNAPSHOTS)]
    runs = sorted({key.split("/")[RUN_PART] for key in keys})
    dropped = [run for run in runs[:-SNAPSHOTS_KEPT] if run != keep]
    for key in keys:
        if key.split("/")[RUN_PART] in dropped:
            store.delete(key)
    if dropped:
        get_logger().info(
            LogEvent.LAKE_SNAPSHOTS_PRUNED,
            msg=f"Dropped snapshots of {len(dropped)} older run(s), keeping {SNAPSHOTS_KEPT}",
            **{LogField.ROWS: len(dropped)},
        )
    return dropped
