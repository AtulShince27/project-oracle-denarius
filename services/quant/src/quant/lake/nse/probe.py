"""Can this machine download NSE's files? Fetches a few days and reports, writing nothing."""

import hashlib
from collections.abc import Callable, Iterable
from datetime import date

from quant.constants.log_events import LogEvent, LogField
from quant.errors import AppError
from quant.lake.constants import EXIT_FAILED, EXIT_OK
from quant.lake.nse.constants import PROBE_DEFAULT_DAYS
from quant.lake.nse.urls import bhavcopy_file
from quant.logs import get_logger

__all__ = ["PROBE_DEFAULT_DAYS", "Fetch", "probe"]

Fetch = Callable[[str], bytes]


def probe(days: Iterable[date], fetch: Fetch) -> int:
    """Try every day, even after a failure, so one run shows the whole picture."""
    exit_code = EXIT_OK
    for day in days:
        file = bhavcopy_file(day)
        fields = {LogField.DAY: day.isoformat(), LogField.URL: file.url}
        try:
            data = fetch(file.url)
        except AppError as err:
            exit_code = EXIT_FAILED
            get_logger().error(
                LogEvent.NSE_PROBE_FAILED,
                msg=f"{day} ({file.format}): {err.detail}",
                **{LogField.CODE: err.code.value},
                **fields,
            )
            continue
        get_logger().info(
            LogEvent.NSE_PROBE_SUCCEEDED,
            msg=f"{day} ({file.format}): {len(data)} bytes",
            **{LogField.BYTES: len(data), LogField.SHA256: hashlib.sha256(data).hexdigest()},
            **fields,
        )
    return exit_code
