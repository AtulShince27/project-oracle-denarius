"""Duration logging around a step, mirroring the API's timed() helper."""

import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from quant.constants.http import DURATION_DECIMALS, MS_PER_SECOND
from quant.constants.log_events import LogField
from quant.logs import get_logger

SUCCEEDED_SUFFIX = ".succeeded"
FAILED_SUFFIX = ".failed"


def elapsed_ms(started: float) -> float:
    return round((time.perf_counter() - started) * MS_PER_SECOND, DURATION_DECIMALS)


def failed_event(event: str) -> str:
    return event.removesuffix(SUCCEEDED_SUFFIX) + FAILED_SUFFIX


@contextmanager
def timed(event: str, msg: str, **fields: Any) -> Iterator[None]:
    """Log `event` (a `*.succeeded` name) with durationMs when the block succeeds.

    A failure is logged at debug with its duration and re-raised; the boundary
    that handles it logs the one error line (engineering standards, rule 4).
    """
    started = time.perf_counter()
    try:
        yield
    except BaseException as err:
        get_logger().debug(
            failed_event(event),
            msg=f"{msg}: failed ({type(err).__name__})",
            **{LogField.DURATION_MS: elapsed_ms(started), LogField.REASON: type(err).__name__},
            **fields,
        )
        raise
    get_logger().info(event, msg=f"{msg}: done", **{LogField.DURATION_MS: elapsed_ms(started)}, **fields)
