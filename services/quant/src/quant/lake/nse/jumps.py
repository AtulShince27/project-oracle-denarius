"""After every rebuild: the price jumps that no known corporate action explains.

NSE's files have left out real splits (2022-2025), and an unadjusted split looks like a crash to
any signal. So the adjusted prices themselves are checked (`unexplained_jumps`), and what is left
goes to clean/corporate_actions/market=IN/jumps.parquet, with a warning for the newest ones.
A jump can also be real news: the owner decides, and adds the action if there was one.

It sees only what moves a price by more than a fifth: a missing 1:5 bonus or an ordinary dividend
does not show. Nor does anything missing on the day of a demerger, which the market's own price
measures. Only a second source (BSE's list, last compared 2026-12-30) can find those.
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
from quant.lake.nse.constants import (
    ACTIONS_KEY,
    ADJUSTED_FROM,
    CLEAN_PRICES_KEY_TEMPLATE,
    CLEAN_PRICES_PREFIX,
    JUMP_WARN_DAYS,
    JUMPS_KEY,
)
from quant.lake.nse.instrument_table import HISTORY_KEY
from quant.lake.research import SHARES_VIEW, Jump, create_views, unexplained_jumps
from quant.lake.snapshots import snapshot
from quant.lake.storage import R2Storage
from quant.lake.tables import schema_of, to_parquet
from quant.logs import get_logger

_TEXT, _DAY, _NUMBER = pa.string(), pa.date32(), pa.float64()
JUMP_SCHEMA = schema_of(
    instrument_id=_TEXT, symbol=_TEXT, day=_DAY, prev_date=_DAY, prev_close=_NUMBER, open=_NUMBER, close=_NUMBER,
    kinds=_TEXT,
)  # fmt: skip


def record_jumps(store: R2Storage, *, run_id: str) -> int | None:
    """Rebuild the table from every year, since a fix or a new rule can change any; None before there are actions."""
    prices = [key for key, _ in store.list_objects(CLEAN_PRICES_PREFIX) if _from_first_action_year(key)]
    actions = _optional(store, ACTIONS_KEY)
    if not prices or actions is None:
        get_logger().info(LogEvent.NSE_JUMPS_SKIPPED, msg="No corporate actions yet: price jumps not checked")
        return None
    found, newest = _find(store, [HISTORY_KEY, *prices], actions)
    snapshot(store, JUMPS_KEY, run_id)
    store.put_bytes(JUMPS_KEY, to_parquet(found, JUMP_SCHEMA))
    for jump in found:
        if jump.day >= newest - timedelta(days=JUMP_WARN_DAYS):
            _warn(jump)
    get_logger().info(
        LogEvent.NSE_JUMPS_SUCCEEDED,
        msg=f"{len(found)} price jumps up to {newest} have no known corporate action",
        **{LogField.ROWS: len(found), LogField.OUTCOME: Outcome.SUCCEEDED.value},
    )
    return len(found)


def _from_first_action_year(key: str) -> bool:
    return key >= CLEAN_PRICES_KEY_TEMPLATE.format(year=ADJUSTED_FROM.year)


def _find(store: R2Storage, keys: Collection[str], actions: bytes) -> tuple[list[Jump], date]:
    """The jumps, and the newest day with a price."""
    with tempfile.TemporaryDirectory() as folder, duckdb.connect() as con:
        root = Path(folder)
        for key in (ACTIONS_KEY, *keys):
            (root / key).parent.mkdir(parents=True, exist_ok=True)
            (root / key).write_bytes(actions if key == ACTIONS_KEY else store.get_bytes(key))
        create_views(con, lambda key: str(root / key))
        (newest,) = con.execute(f"SELECT max(date) FROM {SHARES_VIEW}").fetchone() or (None,)
        return unexplained_jumps(con), newest or date.min


def _optional(store: R2Storage, key: str) -> bytes | None:
    try:
        return store.get_bytes(key)
    except AppError as err:
        if err.code is ErrorCode.LAKE_NOT_FOUND:
            return None
        raise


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
