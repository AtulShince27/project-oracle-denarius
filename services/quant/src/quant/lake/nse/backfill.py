"""Rebuild whole years of NSE clean prices: the 20-year backfill and the daily update.

`lake nse-backfill --from-year A --to-year B` rebuilds each year in turn; a failed year
fails the run but the others still rebuild. `lake nse-update` rebuilds the year of the
latest completed NSE session (in January, the previous year too), which picks up any missing
days on its own. Both then rebuild clean/instruments/, so ids always match the prices.
One command is one run: all its years and the instrument table share a run id. If the lake
itself refuses (wrong key, full bucket), every year stops at once with one clear error, and
the instrument table is left as it was.
"""

import uuid
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime

from quant.constants.errors import ErrorCode
from quant.constants.log_events import LogEvent, LogField, Outcome
from quant.errors import AppError
from quant.lake.calendars import last_completed_session, sessions_between
from quant.lake.constants import EXIT_FAILED, EXIT_OK, Market
from quant.lake.nse.action_table import update_actions
from quant.lake.nse.benchmark import update_benchmark
from quant.lake.nse.clean import LAKE_REFUSALS, Fetch, rebuild_year
from quant.lake.nse.constants import ADJUSTED_FROM
from quant.lake.nse.index_members import update_members
from quant.lake.nse.index_series import IndexFetch
from quant.lake.nse.instrument_table import build_instruments, record_instruments_run
from quant.lake.nse.jumps import record_jumps
from quant.lake.nse.overrides import LinkOverride
from quant.lake.nse.pr_files import collect_pr_files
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
    """The latest session's year; in January the previous year too, so late-December days are never missed."""
    if latest.month == FIRST_MONTH:
        return [latest.year - 1, latest.year]
    return [latest.year]


@dataclass(frozen=True)
class PriceRun:
    exit_code: int
    stopped: bool  # the lake refused or a write stopped part-way: nothing more this run


def rebuild_years(
    years: Iterable[int],
    store: R2Storage,
    fetch: Fetch,
    *,
    now: datetime,
    sessions_for: SessionsFor,
    run_id: str | None = None,
) -> int:
    return _rebuild_prices(years, store, fetch, now=now, sessions_for=sessions_for, run_id=run_id).exit_code


def _rebuild_prices(
    years: Iterable[int],
    store: R2Storage,
    fetch: Fetch,
    *,
    now: datetime,
    sessions_for: SessionsFor,
    run_id: str | None,
) -> PriceRun:
    exit_code = EXIT_OK
    run_id = run_id or run_id_for(now)  # one command is one run: its years' snapshots never prune each other
    pending = list(years)
    for position, year in enumerate(pending):
        try:
            result = rebuild_year(store, fetch, year, sessions_for(year), run_id=run_id, now=now)
        except AppError as err:
            _stopped(year, err.code, err.detail, pending[position + 1 :], run_id)
            return PriceRun(EXIT_FAILED, stopped=True)
        except Exception as err:  # a bug or a library failure: stop with a code and its traceback
            detail = f"unexpected {type(err).__name__}: {err}"
            _stopped(year, ErrorCode.INTERNAL, detail, pending[position + 1 :], run_id, error=err)
            return PriceRun(EXIT_FAILED, stopped=True)
        if result.outcome is not Outcome.SUCCEEDED:
            exit_code = EXIT_FAILED
    return PriceRun(exit_code, stopped=False)


def rebuild_and_link(
    years: Iterable[int],
    store: R2Storage,
    fetch: Fetch,
    *,
    now: datetime,
    sessions_for: SessionsFor,
    overrides: Sequence[LinkOverride],
    index_fetch: IndexFetch,
) -> int:
    """The backfill and the update, in one run: prices, instruments, PR files, actions, jumps, members, benchmark."""
    run_id = run_id_for(now)
    years = list(years)
    prices = _rebuild_prices(years, store, fetch, now=now, sessions_for=sessions_for, run_id=run_id)
    if prices.stopped:
        get_logger().info(
            LogEvent.NSE_INSTRUMENTS_SKIPPED, msg=f"Run {run_id}: instruments not rebuilt (prices stopped)"
        )
        return prices.exit_code
    table = rebuild_instrument_table(store, fetch, now=now, overrides=overrides, run_id=run_id)
    days = [day for year in years for day in sessions_for(year)]
    if not days:
        return combine_exit(prices.exit_code, table)
    pr = collect_pr(days, store, fetch, run_id=run_id)
    actions = rebuild_actions(years, store, run_id=run_id, now=now) if table == EXIT_OK else EXIT_FAILED
    jumps = check_jumps(years, store, run_id=run_id) if actions == EXIT_OK else EXIT_FAILED
    members = rebuild_members(store, fetch, run_id=run_id, now=now) if table == EXIT_OK else EXIT_FAILED
    benchmark = refresh_benchmark(max(days), store, index_fetch, run_id=run_id, now=now)
    return combine_exit(prices.exit_code, table, pr, actions, jumps, members, benchmark)


def _attempt(step: Callable[[], None], event: LogEvent, what: str) -> ErrorCode | None:
    """Run one step after the prices; a failure is logged once with its code (and a bug with its traceback)."""
    try:
        step()
        return None
    except AppError as err:
        code, detail, error = err.code, err.detail, None
    except Exception as err:  # a bug or a library failure: stop with a code and its traceback
        code, detail, error = ErrorCode.INTERNAL, f"unexpected {type(err).__name__}: {err}", err
    get_logger().error(
        event,
        msg=f"{what}: {detail}",
        exc_info=error,
        **{LogField.CODE: code.value, LogField.OUTCOME: Outcome.FAILED.value},
    )
    return code


def collect_pr(days: Sequence[date], store: R2Storage, fetch: Fetch, *, run_id: str) -> int:
    """Keep the PR zip of every session in `days` (from 2010)."""
    results: list[int] = []

    def step() -> None:
        results.append(collect_pr_files(store, fetch, days, latest=max(days)).exit_code)

    failed = _attempt(step, LogEvent.NSE_PR_STOPPED, f"Run {run_id}: PR files stopped")
    return EXIT_FAILED if failed else combine_exit(*results)


def rebuild_actions(years: Sequence[int], store: R2Storage, *, run_id: str, now: datetime) -> int:
    """Rebuild the corporate-actions tables; they link to the instruments, so those must be current."""

    def step() -> None:
        update_actions(store, years, run_id=run_id, now=now)

    failed = _attempt(step, LogEvent.NSE_ACTIONS_FAILED, f"Run {run_id}: corporate actions not rebuilt")
    return EXIT_FAILED if failed else EXIT_OK


def check_jumps(years: Sequence[int], store: R2Storage, *, run_id: str) -> int:
    """List the price jumps no known action explains; finding some is not a failure, being unable to look is."""

    def step() -> None:
        record_jumps(store, [year for year in years if year >= ADJUSTED_FROM.year], run_id=run_id)

    failed = _attempt(step, LogEvent.NSE_JUMPS_FAILED, f"Run {run_id}: price jumps not checked")
    return EXIT_FAILED if failed else EXIT_OK


def rebuild_members(store: R2Storage, fetch: Fetch, *, run_id: str, now: datetime) -> int:
    """Rebuild the Nifty 50 members by date and check today's against NSE's list."""
    failed = _attempt(
        lambda: update_members(store, fetch, run_id=run_id, now=now),
        LogEvent.NSE_MEMBERS_FAILED,
        f"Run {run_id}: index members not rebuilt",
    )
    return EXIT_FAILED if failed else EXIT_OK


def refresh_benchmark(latest: date, store: R2Storage, index_fetch: IndexFetch, *, run_id: str, now: datetime) -> int:
    """Bring the Nifty 50 benchmark up to `latest`."""
    failed = _attempt(
        lambda: update_benchmark(store, index_fetch, latest, run_id=run_id, now=now),
        LogEvent.NSE_BENCHMARK_FAILED,
        f"Run {run_id}: benchmark not updated",
    )
    return EXIT_FAILED if failed else EXIT_OK


def combine_exit(*codes: int) -> int:
    return EXIT_OK if all(code == EXIT_OK for code in codes) else EXIT_FAILED


def rebuild_instrument_table(
    store: R2Storage, fetch: Fetch, *, now: datetime, overrides: Sequence[LinkOverride], run_id: str | None = None
) -> int:
    """Rebuild clean/instruments/ from every clean year; a failure is logged once and run-logged."""
    run = run_id or run_id_for(now)

    def step() -> None:
        build_instruments(store, fetch, run_id=run, now=now, overrides=overrides)

    failed = _attempt(step, LogEvent.NSE_INSTRUMENTS_FAILED, f"Run {run}: instruments not rebuilt")
    if failed and failed not in LAKE_REFUSALS:
        _record_failed(store, run, now)
    return EXIT_FAILED if failed else EXIT_OK


def _record_failed(store: R2Storage, run_id: str, now: datetime) -> None:
    try:
        record_instruments_run(store, run_id=run_id, started=now, outcome=Outcome.FAILED)
    except AppError as err:
        get_logger().warning(
            LogEvent.NSE_INSTRUMENTS_FAILED,
            msg=f"Run {run_id}: the failed instruments run could not be written to runs/: {err.detail}",
            **{LogField.CODE: err.code.value},
        )


def _stopped(
    year: int, code: ErrorCode, detail: str, skipped: list[int], run_id: str, *, error: Exception | None = None
) -> None:
    not_attempted = f"; not attempted: {', '.join(map(str, skipped))}" if skipped else ""
    get_logger().error(
        LogEvent.NSE_CLEAN_STOPPED,
        msg=f"Run {run_id} stopped at {year}: {detail}{not_attempted}",
        exc_info=error,
        **{LogField.CODE: code.value, LogField.OUTCOME: Outcome.FAILED.value},
    )
