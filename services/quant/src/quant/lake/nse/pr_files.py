"""Keep NSE's daily PR zip for every session from 2010, whole, in raw/.

The zip holds the day's corporate actions (the Bc file), which milestone 3 builds the
actions table from. The backfill and the update collect them after the prices, for the same
sessions: a file already in raw/ is never asked for again, so a re-run only fills gaps.
The latest session's file may not be posted yet; that is a warning, and the next run fetches
it. A missing file for any older session means the calendar and NSE disagree, and fails the
run, like a missing bhavcopy. A refusing or full lake stops at once.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date
from itertools import groupby

from quant.constants.errors import ErrorCode
from quant.constants.log_events import LogEvent, LogField, Outcome
from quant.errors import AppError
from quant.lake.constants import EXIT_FAILED, EXIT_OK
from quant.lake.guards import SizeStatus, assess_size
from quant.lake.nse.clean import LAKE_REFUSALS, Fetch
from quant.lake.nse.constants import PR_RAW_YEAR_PREFIX, PR_START
from quant.lake.nse.raw import store_raw
from quant.lake.nse.urls import pr_file
from quant.lake.storage import R2Storage
from quant.logs import get_logger


@dataclass
class PrResult:
    latest: date
    stored: int = 0
    existed: int = 0
    bytes: int = 0
    missing: list[date] = field(default_factory=list)  # NSE has no file for the session
    failed: list[date] = field(default_factory=list)  # NSE answered badly, or the body was not a zip

    @property
    def exit_code(self) -> int:
        """Only the latest session may be missing: NSE may not have posted it yet."""
        late_only = all(day == self.latest for day in self.missing)
        return EXIT_OK if late_only and not self.failed else EXIT_FAILED


def collect_pr_files(
    store: R2Storage,
    fetch: Fetch,
    days: Sequence[date],
    *,
    latest: date,
    measure: Callable[[], int] | None = None,
) -> PrResult:
    """Store each session's PR zip that raw/ does not have yet; the bucket size is checked first."""
    result = PrResult(latest)
    wanted = sorted(day for day in days if day >= PR_START)
    if not wanted:
        return result
    if assess_size((measure or store.total_size)()) is SizeStatus.STOP:
        raise AppError(ErrorCode.LAKE_STORAGE_FULL)
    for year, in_year in groupby(wanted, key=lambda day: day.year):
        _collect_year(store, fetch, year, list(in_year), result)
    return result


def _collect_year(store: R2Storage, fetch: Fetch, year: int, days: list[date], result: PrResult) -> None:
    before = (result.stored, result.existed, result.bytes, len(result.missing), len(result.failed))
    have = {key for key, _ in store.list_objects(PR_RAW_YEAR_PREFIX.format(yyyy=year))}
    for day in days:
        file = pr_file(day)
        if file.raw_key in have:
            result.existed += 1
            continue
        try:
            record = store_raw(store, file, fetch(file.url))
        except AppError as err:
            if err.code in LAKE_REFUSALS:
                raise  # the lake itself is refusing or down: stop, never record that as a day missing
            _day_failed(day, err, result)
            continue
        result.stored += 1
        result.bytes += record.bytes
    _year_finished(year, result, before)


def _day_failed(day: date, err: AppError, result: PrResult) -> None:
    (result.missing if err.code is ErrorCode.NSE_FILE_MISSING else result.failed).append(day)
    late = err.code is ErrorCode.NSE_FILE_MISSING and day == result.latest
    log = get_logger().warning if late else get_logger().error
    note = "; NSE may not have posted it yet, the next run fetches it" if late else ""
    log(
        LogEvent.NSE_PR_DAY_FAILED,
        msg=f"{day}: no PR file stored ({err.detail}){note}",
        **{LogField.DAY: day.isoformat(), LogField.CODE: err.code.value},
    )


def _year_finished(year: int, result: PrResult, before: tuple[int, int, int, int, int]) -> None:
    stored, existed, size = result.stored - before[0], result.existed - before[1], result.bytes - before[2]
    missing, failed = result.missing[before[3] :], result.failed[before[4] :]
    trouble = [day for day in missing if day != result.latest] + failed
    outcome = Outcome.FAILED if trouble else Outcome.SUCCEEDED
    log = get_logger().error if trouble else (get_logger().warning if missing else get_logger().info)
    gaps = f", missing {', '.join(map(str, missing))}" if missing else ""
    bad = f", failed {', '.join(map(str, failed))}" if failed else ""
    log(
        LogEvent.NSE_PR_YEAR_FINISHED,
        msg=f"{year}: {stored} PR files stored, {existed} already stored ({size} bytes new){gaps}{bad}: {outcome}",
        **{LogField.BYTES: size, LogField.ROWS: stored, LogField.OUTCOME: outcome.value},
    )
