"""Can this machine download, and optionally read, NSE's files? Reports per day and writes nothing."""

import hashlib
from collections.abc import Callable, Iterable
from datetime import date
from typing import Any

from quant.constants.log_events import LogEvent, LogField
from quant.errors import AppError
from quant.lake.constants import EXIT_FAILED, EXIT_OK
from quant.lake.nse.constants import INDEX_LIST_URL, INDEX_NAME, PROBE_DEFAULT_DAYS, PROBE_INDEX_SPAN
from quant.lake.nse.index_members import parse_index_list
from quant.lake.nse.index_series import IndexFetch, Series, parse_series
from quant.lake.nse.parse import parse_bhavcopy
from quant.lake.nse.urls import BhavcopyFile, bhavcopy_file
from quant.logs import get_logger

__all__ = ["PROBE_DEFAULT_DAYS", "Fetch", "probe", "probe_index", "probe_index_list"]

Fetch = Callable[[str], bytes]


def _check_day(file: BhavcopyFile, fetch: Fetch, *, parse: bool) -> tuple[str, dict[str, Any]]:
    data = fetch(file.url)
    summary = f"{len(data)} bytes"
    fields: dict[str, Any] = {LogField.BYTES: len(data), LogField.SHA256: hashlib.sha256(data).hexdigest()}
    if parse:
        table = parse_bhavcopy(file, data)
        summary += f", {table.num_rows} rows"
        fields[LogField.ROWS] = table.num_rows
    return summary, fields


def probe(days: Iterable[date], fetch: Fetch, *, parse: bool = False) -> int:
    """Try every day, even after a failure, so one run shows the whole picture."""
    exit_code = EXIT_OK
    for day in days:
        file = bhavcopy_file(day)
        fields = {LogField.DAY: day.isoformat(), LogField.URL: file.url}
        try:
            summary, extra = _check_day(file, fetch, parse=parse)
        except AppError as err:
            exit_code = EXIT_FAILED
            get_logger().error(
                LogEvent.NSE_PROBE_FAILED,
                msg=f"{day} ({file.format}): {err.detail}",
                **{LogField.CODE: err.code.value},
                **fields,
            )
            continue
        get_logger().info(LogEvent.NSE_PROBE_SUCCEEDED, msg=f"{day} ({file.format}): {summary}", **extra, **fields)
    return exit_code


def probe_index(fetch: IndexFetch) -> int:
    """Ask NSE Indices for a few days of each Nifty 50 series; it is another site than NSE's archive."""
    exit_code = EXIT_OK
    first, last = PROBE_INDEX_SPAN
    for series in Series:
        what = f"{INDEX_NAME} {series} {first} to {last}"
        try:
            days = len(parse_series(series, fetch(series, first, last)))
        except AppError as err:
            exit_code = EXIT_FAILED
            get_logger().error(
                LogEvent.NSE_PROBE_FAILED, msg=f"{what}: {err.detail}", **{LogField.CODE: err.code.value}
            )
            continue
        get_logger().info(LogEvent.NSE_PROBE_SUCCEEDED, msg=f"{what}: {days} days", **{LogField.ROWS: days})
    return exit_code


def probe_index_list(fetch: Fetch) -> int:
    """Read NSE's published list of today's Nifty 50 members."""
    fields = {LogField.URL: INDEX_LIST_URL}
    try:
        members = parse_index_list(fetch(INDEX_LIST_URL))
    except AppError as err:
        get_logger().error(
            LogEvent.NSE_PROBE_FAILED,
            msg=f"{INDEX_NAME} list: {err.detail}",
            **{LogField.CODE: err.code.value},
            **fields,
        )
        return EXIT_FAILED
    get_logger().info(
        LogEvent.NSE_PROBE_SUCCEEDED,
        msg=f"{INDEX_NAME} list: {len(members)} members",
        **{LogField.ROWS: len(members)},
        **fields,
    )
    return EXIT_OK
