"""The gate in front of the scheduled `lake nse-update`.

The weekday schedule runs twice (20:00 and 23:00 IST) and on holidays too, so most runs
have nothing to do: if the clean year already holds the latest session, the run says so and
stops. The 20:00 run passes `--if-published`: a file NSE has not posted yet is then a
warning, and the 23:00 run tries again. Without the flag a missing file fails the rebuild,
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
from quant.lake.nse.clean import Fetch, clean_key
from quant.lake.nse.raw import store_raw
from quant.lake.nse.urls import bhavcopy_file
from quant.lake.storage import R2Storage
from quant.logs import get_logger


class Gate(StrEnum):
    GO = "go"
    NOTHING_NEW = "nothing_new"
    NOT_PUBLISHED = "not_published"


def check_latest(store: R2Storage, fetch: Fetch, latest: date, *, if_published: bool) -> Gate:
    """Whether the update should rebuild; lake and NSE errors other than a late file raise."""
    fields = {LogField.DAY: latest.isoformat()}
    newest = _newest_clean_day(store, latest.year)
    if newest is not None and newest >= latest:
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


def _newest_clean_day(store: R2Storage, year: int) -> date | None:
    try:
        data = store.get_bytes(clean_key(year))
    except AppError as err:
        if err.code is not ErrorCode.LAKE_NOT_FOUND:
            raise
        return None
    newest = pc.max(pq.read_table(io.BytesIO(data), columns=["date"])["date"]).as_py()
    return newest if isinstance(newest, date) else None


def _published(store: R2Storage, fetch: Fetch, day: date) -> bool:
    """Download the day's file into raw/ if NSE has it; False only for a file that is not there yet."""
    file = bhavcopy_file(day)
    try:
        store_raw(store, file, fetch(file.url))
    except AppError as err:
        if err.code is ErrorCode.NSE_FILE_MISSING:
            return False
        raise
    return True
