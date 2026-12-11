"""Duration logging around a step, mirroring the API's timed() helper."""

import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from quant.constants.http import DURATION_DECIMALS, MS_PER_SECOND
from quant.constants.log_events import LogField
from quant.logs import get_logger


def elapsed_ms(started: float) -> float:
    return round((time.perf_counter() - started) * MS_PER_SECOND, DURATION_DECIMALS)


@contextmanager
def timed(event: str, msg: str, **fields: Any) -> Iterator[None]:
    """Log `event` with durationMs when the block succeeds.

    Failures are logged once, by the caller that handles them (engineering standards, rule 4).
    """
    started = time.perf_counter()
    yield
    get_logger().info(event, msg=msg, **{LogField.DURATION_MS: elapsed_ms(started)}, **fields)
