"""Rebuild whole years of NSE clean prices: the 20-year backfill and the daily update.

`lake nse-backfill --from-year A --to-year B` rebuilds each year in turn; a failed year
fails the run but the others still rebuild. `lake nse-update` rebuilds the year of the
latest completed NSE session (in January, the previous year too), which picks up any missing
days on its own. Both then rebuild clean/instruments/, so ids always match the prices.
One command is one run: all its years and the instrument table share a run id. If the lake
itself refuses (wrong key, full bucket), every year stops at once with one clear error.
"""

import uuid
from collections.abc import Callable, Iterable
from datetime import UTC, date, datetime

from quant.constants.errors import ErrorCode
from quant.constants.log_events import LogEvent, LogField, Outcome
from quant.errors import AppError
from quant.lake.calendars import last_completed_session, sessions_between
from quant.lake.constants import EXIT_FAILED, EXIT_OK, Market
from quant.lake.nse.clean import Fetch, rebuild_year
from quant.lake.nse.instrument_table import build_instruments
from quant.lake.nse.overrides import load_overrides
from quant.lake.storage import R2Storage
from quant.logs import get_logger

RUN_ID_TEMPLATE = "{now:%Y%m%dT%H%M%SZ}-{suffix}"
RUN_ID_SUFFIX_LENGTH = 8
FIRST_MONTH, FIRST_DAY, LAST_MONTH, LAST_DAY = 1, 1, 12, 31

SessionsFor = Callable[[int], list[date]]
INSTRUMENTS_STEP = "instruments"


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
    """The latest session's year; in January the previous year too, so late-December days are never missed."""
    if latest.month == FIRST_MONTH:
        return [latest.year - 1, latest.year]
    return [latest.year]


def rebuild_years(
    years: Iterable[int],
    store: R2Storage,
    fetch: Fetch,
    *,
    now: datetime,
    sessions_for: SessionsFor,
    run_id: str | None = None,
) -> int:
    exit_code = EXIT_OK
    run_id = run_id or run_id_for(now)  # one command is one run: its years' snapshots never prune each other
    pending = list(years)
    for position, year in enumerate(pending):
        try:
            result = rebuild_year(store, fetch, year, sessions_for(year), run_id=run_id, now=now)
        except AppError as err:  # the lake refused or a write stopped part-way: nothing more this run
            _stopped(year, err.code, err.detail, pending[position + 1 :], run_id)
            return EXIT_FAILED
        except Exception as err:  # a bug or a library failure: stop with a code, not a traceback
            _stopped(
                year, ErrorCode.INTERNAL, f"unexpected {type(err).__name__}: {err}", pending[position + 1 :], run_id
            )
            return EXIT_FAILED
        if result.outcome is not Outcome.SUCCEEDED:
            exit_code = EXIT_FAILED
    return exit_code


def rebuild_instrument_table(store: R2Storage, fetch: Fetch, *, now: datetime, run_id: str | None = None) -> int:
    """Rebuild clean/instruments/ from every clean year, with the owner's overrides."""
    run_id = run_id or run_id_for(now)
    try:
        result = build_instruments(store, fetch, run_id=run_id, now=now, overrides=load_overrides())
    except AppError as err:
        _stopped(INSTRUMENTS_STEP, err.code, err.detail, [], run_id)
        return EXIT_FAILED
    except Exception as err:  # a bug or a library failure: stop with a code, not a traceback
        _stopped(INSTRUMENTS_STEP, ErrorCode.INTERNAL, f"unexpected {type(err).__name__}: {err}", [], run_id)
        return EXIT_FAILED
    return EXIT_OK if result.outcome is Outcome.SUCCEEDED else EXIT_FAILED


def _stopped(year: int | str, code: ErrorCode, detail: str, skipped: list[int], run_id: str) -> None:
    not_attempted = f"; not attempted: {', '.join(map(str, skipped))}" if skipped else ""
    get_logger().error(
        LogEvent.NSE_CLEAN_STOPPED,
        msg=f"Run {run_id} stopped at {year}: {detail}{not_attempted}",
        **{LogField.CODE: code.value, LogField.OUTCOME: Outcome.FAILED.value},
    )
