"""The gate in front of the scheduled `lake nse-update`.

The weekday schedule runs twice (20:00 and 23:00 IST) and on holidays too, so most runs
have nothing to do: if the clean year, the instruments table, the corporate actions, the
Nifty 50 members and the benchmark all reach the latest session, the run says so and stops. A run whose
later steps failed is retried by the next one, because one of those is then behind. When only
the benchmark is behind (its site posts later than NSE), only that is refreshed.

The 20:00 run passes `--if-published`: a file NSE has not posted yet is then a warning, and
the 23:00 run tries again. Without the flag a missing file fails the rebuild,
as it always has, so the last run of the day is the one that raises the alarm.
"""

import io
from datetime import date
from enum import StrEnum

import pyarrow.compute as pc
import pyarrow.parquet as pq

from quant.constants.errors import ErrorCode
from quant.constants.log_events import LogEvent, LogField
from quant.errors import AppError
from quant.lake.nse.action_table import actions_through
from quant.lake.nse.clean import Fetch, clean_key
from quant.lake.nse.constants import BENCHMARK_KEY, PR_START
from quant.lake.nse.index_members import members_state
from quant.lake.nse.instrument_table import INSTRUMENTS_KEY
from quant.lake.nse.raw import store_raw
from quant.lake.nse.urls import bhavcopy_file, pr_file
from quant.lake.storage import R2Storage
from quant.logs import get_logger

DATE = "date"  # clean prices and the benchmark: the trading day
LAST_DATE = "last_date"  # instruments table: an instrument's newest trading day


class Gate(StrEnum):
    GO = "go"
    NOTHING_NEW = "nothing_new"
    BENCHMARK_BEHIND = "benchmark_behind"  # everything but the benchmark is current
    NOT_PUBLISHED = "not_published"


def check_latest(store: R2Storage, fetch: Fetch, latest: date, *, if_published: bool) -> Gate:
    """Whether the update should rebuild; lake and NSE errors other than a late file raise."""
    fields = {LogField.DAY: latest.isoformat()}
    if (
        _covers(store, clean_key(latest.year), DATE, latest)
        and _covers(store, INSTRUMENTS_KEY, LAST_DATE, latest)
        and (latest < PR_START or (_actions_current(store, latest) and _members_current(store, latest)))
    ):
        if not _covers(store, BENCHMARK_KEY, DATE, latest):
            get_logger().info(
                LogEvent.NSE_UPDATE_BENCHMARK_BEHIND,
                msg=f"{latest} is in the clean prices; only the Nifty 50 benchmark is behind",
                **fields,
            )
            return Gate.BENCHMARK_BEHIND
        get_logger().info(
            LogEvent.NSE_UPDATE_NOTHING_NEW, msg=f"{latest} is already in the clean prices: nothing new", **fields
        )
        return Gate.NOTHING_NEW
    if if_published and not _published(store, fetch, latest):
        get_logger().warning(
            LogEvent.NSE_UPDATE_NOT_PUBLISHED,
            msg=f"NSE has not published {latest} yet; the next scheduled run will try again",
            **fields,
        )
        return Gate.NOT_PUBLISHED
    return Gate.GO


def _covers(store: R2Storage, key: str, column: str, day: date) -> bool:
    """Whether the newest date in `column` of the table at `key` is `day` or later; no table = False."""
    try:
        data = store.get_bytes(key)
    except AppError as err:
        if err.code is not ErrorCode.LAKE_NOT_FOUND:
            raise
        return False
    newest = pc.max(pq.read_table(io.BytesIO(data), columns=[column])[column]).as_py()
    return isinstance(newest, date) and newest >= day


def _actions_current(store: R2Storage, latest: date) -> bool:
    """The latest PR file is in raw/ and its corporate actions are in the clean tables."""
    through = actions_through(store) if _stored(store, pr_file(latest).raw_key) else None
    return through is not None and through >= latest


def _members_current(store: R2Storage, latest: date) -> bool:
    state = members_state(store)
    return state is not None and state.through >= latest


def _stored(store: R2Storage, key: str) -> bool:
    try:
        store.get_bytes(key)
    except AppError as err:
        if err.code is not ErrorCode.LAKE_NOT_FOUND:
            raise
        return False
    return True


def _published(store: R2Storage, fetch: Fetch, day: date) -> bool:
    """Download the day's file into raw/ if NSE has it; False only for a file that is not there yet."""
    file = bhavcopy_file(day)
    if _stored(store, file.raw_key):
        return True
    try:
        store_raw(store, file, fetch(file.url))
    except AppError as err:
        if err.code is ErrorCode.NSE_FILE_MISSING:
            return False
        raise
    return True
