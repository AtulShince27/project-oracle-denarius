"""After every rebuild: the price jumps that no known corporate action explains.

NSE's files have left out real splits (2022-2025), and an unadjusted split looks like a crash to
any signal. So the adjusted prices themselves are checked (`unexplained_jumps`), and what is left
goes to clean/corporate_actions/market=IN/jumps.parquet, with a warning for the newest ones.
A jump can also be real news: the owner decides, and adds the action if there was one.
"""

import tempfile
from collections.abc import Collection
from datetime import date, timedelta
from pathlib import Path

import duckdb
import pyarrow as pa

from quant.constants.errors import ErrorCode
from quant.constants.log_events import LogEvent, LogField, Outcome
from quant.errors import AppError
from quant.lake.nse.action_fixes import FIXES_FILE
from quant.lake.nse.constants import ACTIONS_KEY, CLEAN_PRICES_KEY_TEMPLATE, JUMP_WARN_DAYS, JUMPS_KEY
from quant.lake.nse.instrument_table import HISTORY_KEY
from quant.lake.research import SHARES_VIEW, Jump, create_views, unexplained_jumps
from quant.lake.snapshots import snapshot
from quant.lake.storage import R2Storage
from quant.lake.tables import read_rows, schema_of, to_parquet
from quant.logs import get_logger

_TEXT, _DAY, _NUMBER = pa.string(), pa.date32(), pa.float64()
JUMP_SCHEMA = schema_of(
    instrument_id=_TEXT, symbol=_TEXT, day=_DAY, prev_date=_DAY, prev_close=_NUMBER, open=_NUMBER, close=_NUMBER,
    kinds=_TEXT,
)  # fmt: skip


def record_jumps(store: R2Storage, years: Collection[int], *, run_id: str) -> int:
    """Check `years`, replace their rows in the table and warn about the newest; how many they have."""
    if not years or _optional(store, ACTIONS_KEY) is None:
        get_logger().info(
            LogEvent.NSE_JUMPS_SKIPPED, msg="No corporate actions for these years: price jumps not checked"
        )
        return 0
    found, latest = _find(store, set(years))
    rows = sorted([*found, *(j for j in _recorded(store) if j.day.year not in years)], key=lambda j: (j.day, j.symbol))
    snapshot(store, JUMPS_KEY, run_id)
    store.put_bytes(JUMPS_KEY, to_parquet(rows, JUMP_SCHEMA))
    for jump in found:
        if jump.day >= latest - timedelta(days=JUMP_WARN_DAYS):
            _warn(jump)
    get_logger().info(
        LogEvent.NSE_JUMPS_SUCCEEDED,
        msg=f"{len(found)} price jumps in {min(years)}-{max(years)} have no known corporate action",
        **{LogField.ROWS: len(found), LogField.OUTCOME: Outcome.SUCCEEDED.value},
    )
    return len(found)


def _find(store: R2Storage, years: set[int]) -> tuple[list[Jump], date]:
    """The jumps of `years` and the newest priced day; the year before is read for the first session's last close."""
    with tempfile.TemporaryDirectory() as folder, duckdb.connect() as con:
        root = Path(folder)
        keys = [HISTORY_KEY, ACTIONS_KEY, *(CLEAN_PRICES_KEY_TEMPLATE.format(year=year) for year in years)]
        before = CLEAN_PRICES_KEY_TEMPLATE.format(year=min(years) - 1)
        for key in dict.fromkeys([*keys, before]):
            data = _optional(store, key) if key == before else store.get_bytes(key)
            if data is not None:
                (root / key).parent.mkdir(parents=True, exist_ok=True)
                (root / key).write_bytes(data)
        create_views(con, lambda key: str(root / key))
        jumps = [jump for jump in unexplained_jumps(con) if jump.day.year in years]
        (newest,) = con.execute(f"SELECT max(date) FROM {SHARES_VIEW}").fetchone() or (date.min,)
    return jumps, newest


def _optional(store: R2Storage, key: str) -> bytes | None:
    try:
        return store.get_bytes(key)
    except AppError as err:
        if err.code is ErrorCode.LAKE_NOT_FOUND:
            return None
        raise


def _recorded(store: R2Storage) -> list[Jump]:
    return [] if _optional(store, JUMPS_KEY) is None else [Jump(**row) for row in read_rows(store, JUMPS_KEY)]


def _warn(jump: Jump) -> None:
    known = f"the {jump.kinds} we know of does not explain it" if jump.kinds else "we know of no corporate action"
    get_logger().warning(
        LogEvent.NSE_JUMPS_UNEXPLAINED,
        msg=(
            f"{jump.symbol} opened at {jump.open / jump.prev_close:.2f} times its last close on {jump.day} and {known}"
            f": if a split, bonus or demerger is missing, add it to {FIXES_FILE}"
        ),
        **{LogField.DAY: jump.day.isoformat()},
    )
