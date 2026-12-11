"""Rebuild whole years of NSE clean prices: the 20-year backfill and the daily update.

`lake nse-backfill --from-year A --to-year B` rebuilds each year in turn; a failed year
fails the run but the others still rebuild. `lake nse-update` rebuilds the year of the
latest completed NSE session, which picks up any missing days on its own. If the lake
itself refuses (wrong key, full bucket), every year stops at once with one clear error.
"""

import uuid
from collections.abc import Callable, Iterable
from datetime import UTC, date, datetime

from quant.constants.log_events import LogEvent, LogField, Outcome
from quant.errors import AppError
from quant.lake.calendars import last_completed_session, sessions_between
from quant.lake.constants import EXIT_FAILED, EXIT_OK, Market
from quant.lake.nse.clean import Fetch, rebuild_year
from quant.lake.storage import R2Storage
from quant.logs import get_logger

RUN_ID_TEMPLATE = "{now:%Y%m%dT%H%M%SZ}-{suffix}"
RUN_ID_SUFFIX_LENGTH = 8
FIRST_MONTH, FIRST_DAY, LAST_MONTH, LAST_DAY = 1, 1, 12, 31

SessionsFor = Callable[[int], list[date]]


def run_id_for(now: datetime) -> str:
    """A run id that sorts by time (snapshots are pruned by it) and is unique within a second."""
    return RUN_ID_TEMPLATE.format(now=now.astimezone(UTC), suffix=uuid.uuid4().hex[:RUN_ID_SUFFIX_LENGTH])


def sessions_in_year(year: int) -> list[date]:
    """Every NSE session in `year` up to the latest completed one."""
    end = min(date(year, LAST_MONTH, LAST_DAY), last_completed_session(Market.INDIA, datetime.now(UTC)))
    return sessions_between(Market.INDIA, date(year, FIRST_MONTH, FIRST_DAY), end)


def latest_session() -> date:
    return last_completed_session(Market.INDIA, datetime.now(UTC))


def update_years(latest: date) -> list[int]:
    return [latest.year]


def rebuild_years(
    years: Iterable[int], store: R2Storage, fetch: Fetch, *, now: datetime, sessions_for: SessionsFor
) -> int:
    exit_code = EXIT_OK
    for year in years:
        try:
            result = rebuild_year(store, fetch, year, sessions_for(year), run_id=run_id_for(now), now=now)
        except AppError as err:  # the lake refused: nothing more can be written this run
            get_logger().error(
                LogEvent.NSE_CLEAN_STOPPED,
                msg=f"{year}: {err.detail}",
                **{LogField.CODE: err.code.value, LogField.OUTCOME: Outcome.FAILED.value},
            )
            return EXIT_FAILED
        if result.outcome is not Outcome.SUCCEEDED:
            exit_code = EXIT_FAILED
    return exit_code
