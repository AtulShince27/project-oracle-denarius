"""Opens the local copy of the lake and keeps it fresh while the service runs."""

import asyncio
from pathlib import Path
from typing import Protocol

from quant.constants.errors import ErrorCode
from quant.constants.log_events import LogEvent, LogField
from quant.errors import AppError
from quant.lake.constants import COPY_REFRESH_SECONDS
from quant.lake.local_copy import LakeCopy, Refresh
from quant.lake.settings import Access, LakeSettings
from quant.lake.storage import R2Storage, make_client
from quant.logs import get_logger


class Refreshable(Protocol):
    def refresh(self) -> Refresh: ...


def open_copy(folder: Path, settings: LakeSettings | None = None) -> LakeCopy | None:
    """The copy kept in `folder`, read with the read-only key; None, with the reason logged, when keys are missing."""
    lake = settings or LakeSettings()
    try:
        client = make_client(lake, Access.READ)
    except AppError as err:
        get_logger().warning(
            LogEvent.LAKE_COPY_DISABLED,
            msg=f"The lake is off, so prices will come from Yahoo. {err.detail}",
            **{LogField.CODE: err.code.value},
        )
        return None
    folder.mkdir(parents=True, exist_ok=True)
    return LakeCopy(R2Storage(client, lake.r2_bucket), folder)


async def keep_fresh(copy: Refreshable, *, every: float = COPY_REFRESH_SECONDS) -> None:
    """Refresh now and then every `every` seconds until cancelled; a failure is logged and tried again."""
    while True:
        await asyncio.to_thread(_refresh, copy)
        await asyncio.sleep(every)


def _refresh(copy: Refreshable) -> None:
    try:
        copy.refresh()
    except AppError as err:
        _failed(err.code, err.detail)
    except Exception as err:  # a full disk or a bug must not end the timer: log it with its traceback
        _failed(ErrorCode.INTERNAL, f"unexpected {type(err).__name__}: {err}", err)


def _failed(code: ErrorCode, detail: str, error: Exception | None = None) -> None:
    log = get_logger().error if error else get_logger().warning
    log(
        LogEvent.LAKE_COPY_FAILED,
        msg=f"The local copy was not refreshed and stays as it was: {detail}",
        exc_info=error,
        **{LogField.CODE: code.value},
    )
