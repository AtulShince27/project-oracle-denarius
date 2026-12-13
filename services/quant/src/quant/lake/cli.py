"""`lake` command: operational checks for the data lake.

uv run lake check-connection [--access read|write|both]
uv run lake size
uv run lake nse-probe [--date YYYY-MM-DD ...] [--parse]
uv run lake nse-link --from YYYY-MM-DD --to YYYY-MM-DD
uv run lake nse-holidays --from-year YYYY --to-year YYYY
uv run lake nse-backfill --from-year YYYY --to-year YYYY
uv run lake nse-update
"""

import argparse
import sys
import uuid
from collections.abc import Callable, Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager
from datetime import UTC, date, datetime
from typing import Protocol

from quant.config import get_settings
from quant.constants.errors import ErrorCode
from quant.constants.log_events import LogEvent, LogField
from quant.errors import AppError
from quant.lake.calendars import sessions_between
from quant.lake.connection import CheckResult, Store, check_read_key, check_write_key
from quant.lake.constants import EXIT_FAILED, EXIT_OK, FIRST_LAKE_YEAR, Market
from quant.lake.guards import SizeStatus, assess_size
from quant.lake.nse.backfill import (
    SessionsFor,
    latest_session,
    rebuild_and_link,
    sessions_in_year,
    update_years,
)
from quant.lake.nse.download import NseDownloader, make_http_client
from quant.lake.nse.holidays import check_known_holidays
from quant.lake.nse.linkcheck import link_check
from quant.lake.nse.overrides import load_overrides
from quant.lake.nse.probe import PROBE_DEFAULT_DAYS, Fetch, probe
from quant.lake.nse.update import Gate, check_latest
from quant.lake.settings import Access, LakeSettings
from quant.lake.storage import R2Storage, make_client
from quant.logs import configure_logging, get_logger

BOTH = "both"


class SizedStore(Store, Protocol):
    def total_size(self, prefix: str = "") -> int: ...


StorageFactory = Callable[[LakeSettings, Access], SizedStore]
FetchFactory = Callable[[], AbstractContextManager[Fetch]]


@contextmanager
def build_fetch() -> Iterator[Fetch]:
    with make_http_client() as client:
        yield NseDownloader(client).fetch


def build_write_lake() -> R2Storage:
    """The job's lake: writing clean files needs the Object Read & Write key."""
    settings = LakeSettings()
    return R2Storage(make_client(settings, Access.WRITE), settings.r2_bucket)


def build_storage(settings: LakeSettings, access: Access) -> SizedStore:
    return R2Storage(make_client(settings, access), settings.r2_bucket)


def _check_one(access: Access, settings: LakeSettings, factory: StorageFactory, run_id: str) -> CheckResult:
    try:
        store = factory(settings, access)
    except AppError as err:
        return CheckResult(access.value, [f"{err.code.value}: {err.detail}"])
    checker = check_read_key if access is Access.READ else check_write_key
    return checker(store, run_id)


def check_connection(access: str, settings: LakeSettings, factory: StorageFactory) -> int:
    run_id = uuid.uuid4().hex
    levels = [Access.READ, Access.WRITE] if access == BOTH else [Access(access)]
    exit_code = EXIT_OK
    for level in levels:
        result = _check_one(level, settings, factory, run_id)
        if result.passed:
            get_logger().info(
                LogEvent.LAKE_CHECK_PASSED, msg=f"{level} key behaves as expected", **{LogField.ACCESS: level.value}
            )
            continue
        exit_code = EXIT_FAILED
        get_logger().error(
            LogEvent.LAKE_CHECK_FAILED,
            msg=f"{level} key check failed: {'; '.join(result.problems)}",
            **{LogField.ACCESS: level.value},
        )
    return exit_code


def size(settings: LakeSettings, factory: StorageFactory) -> int:
    try:
        total = factory(settings, Access.READ).total_size()
    except AppError as err:
        get_logger().error(LogEvent.LAKE_SIZE_FAILED, msg=err.detail, **{LogField.CODE: err.code.value})
        return EXIT_FAILED
    status = assess_size(total)
    log = {SizeStatus.OK: get_logger().info, SizeStatus.WARN: get_logger().warning, SizeStatus.STOP: get_logger().error}
    log[status](
        LogEvent.LAKE_SIZE_MEASURED,
        msg=f"Lake holds {total} bytes: {status}",
        **{LogField.BYTES: total, LogField.STATUS: status.value},
    )
    return EXIT_FAILED if status is SizeStatus.STOP else EXIT_OK


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="lake", description="Oracle Denarius data lake checks")
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check-connection", help="prove each R2 key has exactly its intended access")
    check.add_argument("--access", choices=[Access.READ.value, Access.WRITE.value, BOTH], default=BOTH)
    commands.add_parser("size", help="measure the bucket against the 7 GB warn and 9 GB stop limits")
    nse = commands.add_parser("nse-probe", help="check this machine can download NSE's daily files (writes nothing)")
    nse.add_argument("--date", dest="dates", action="append", type=date.fromisoformat, metavar="YYYY-MM-DD")
    nse.add_argument("--parse", action="store_true", help="also read each file and report its row count")
    backfill = commands.add_parser("nse-backfill", help="rebuild whole years of NSE clean prices (needs the write key)")
    backfill.add_argument("--from-year", dest="first_year", required=True, type=int, metavar="YYYY")
    backfill.add_argument("--to-year", dest="last_year", required=True, type=int, metavar="YYYY")
    update = commands.add_parser("nse-update", help="rebuild the year of the latest NSE session (needs the write key)")
    update.add_argument(
        "--if-published",
        action="store_true",
        help="if NSE has not posted the latest session's file yet, warn and exit cleanly (the 20:00 IST run)",
    )
    holidays = commands.add_parser("nse-holidays", help="ask NSE for a file on every calendar holiday (writes nothing)")
    holidays.add_argument("--from-year", dest="first_year", required=True, type=int, metavar="YYYY")
    holidays.add_argument("--to-year", dest="last_year", required=True, type=int, metavar="YYYY")
    linker = commands.add_parser(
        "nse-link", help="link a range of NSE days into instruments and report (writes nothing)"
    )
    linker.add_argument("--from", dest="first", required=True, type=date.fromisoformat, metavar="YYYY-MM-DD")
    linker.add_argument("--to", dest="last", required=True, type=date.fromisoformat, metavar="YYYY-MM-DD")
    return parser


def _years(parser: argparse.ArgumentParser, args: argparse.Namespace, latest: date) -> list[int]:
    if args.command == "nse-update":
        return update_years(latest)
    first, last = args.first_year, args.last_year
    if first > last:
        parser.error("--from-year must not be after --to-year")
    if first < FIRST_LAKE_YEAR or last > latest.year:
        parser.error(f"years must lie between {FIRST_LAKE_YEAR} and {latest.year}")
    years: list[int] = list(range(first, last + 1))
    return years


def _rebuild(
    years: list[int],
    fetch_factory: FetchFactory,
    lake_factory: Callable[[], R2Storage],
    sessions_for: SessionsFor,
    gate: tuple[date, bool] | None = None,
) -> int:
    """nse-backfill and nse-update: overrides and settings first, so a bad one stops before any download.

    `gate` (nse-update only) is the latest session and the --if-published flag: see nse/update.py.
    """
    try:
        overrides = load_overrides()
    except AppError as err:
        get_logger().error(LogEvent.NSE_INSTRUMENTS_FAILED, msg=err.detail, **{LogField.CODE: err.code.value})
        return EXIT_FAILED
    try:
        lake = lake_factory()
    except AppError as err:
        get_logger().error(LogEvent.NSE_CLEAN_STOPPED, msg=err.detail, **{LogField.CODE: err.code.value})
        return EXIT_FAILED
    with fetch_factory() as fetch:
        stop = None if gate is None else _gate_exit(lake, fetch, *gate)
        if stop is not None:
            return stop
        now = datetime.now(UTC)
        return rebuild_and_link(years, lake, fetch, now=now, sessions_for=sessions_for, overrides=overrides)


def _gate_exit(lake: R2Storage, fetch: Fetch, latest: date, if_published: bool) -> int | None:
    """None: go ahead with the rebuild. Otherwise the exit code to stop with (see nse/update.py)."""
    try:
        gate = check_latest(lake, fetch, latest, if_published=if_published)
    except AppError as err:
        get_logger().error(LogEvent.NSE_CLEAN_STOPPED, msg=err.detail, **{LogField.CODE: err.code.value})
        return EXIT_FAILED
    except Exception as err:  # a bug or a library failure: stop with a code and its traceback
        detail = f"update check failed: unexpected {type(err).__name__}: {err}"
        get_logger().error(
            LogEvent.NSE_CLEAN_STOPPED, msg=detail, exc_info=err, **{LogField.CODE: ErrorCode.INTERNAL.value}
        )
        return EXIT_FAILED
    return None if gate is Gate.GO else EXIT_OK


def main(
    argv: Sequence[str] | None = None,
    *,
    storage_factory: StorageFactory = build_storage,
    settings_factory: Callable[[], LakeSettings] = LakeSettings,
    fetch_factory: FetchFactory = build_fetch,
    lake_factory: Callable[[], R2Storage] = build_write_lake,
    sessions_for: SessionsFor = sessions_in_year,
    latest_session: Callable[[], date] = latest_session,
) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    app = get_settings()
    configure_logging(app.log_level, json=app.log_json)
    if args.command in ("nse-backfill", "nse-update"):
        latest = latest_session()
        gate = (latest, args.if_published) if args.command == "nse-update" else None
        return _rebuild(_years(parser, args, latest), fetch_factory, lake_factory, sessions_for, gate)
    if args.command == "nse-holidays":
        latest = latest_session()
        years = _years(parser, args, latest)
        last = min(date(years[-1], 12, 31), latest)
        with fetch_factory() as fetch:
            result = check_known_holidays(Market.INDIA, date(years[0], 1, 1), last, fetch)
        return EXIT_FAILED if result.trading_days or result.unchecked else EXIT_OK
    if args.command == "nse-link":
        if args.first > args.last:
            parser.error("--from must not be after --to")
        with fetch_factory() as fetch:
            return link_check(sessions_between(Market.INDIA, args.first, args.last), fetch)
    if args.command == "nse-probe":
        with fetch_factory() as fetch:
            return probe(args.dates or PROBE_DEFAULT_DAYS, fetch, parse=args.parse)
    lake_settings = settings_factory()
    if args.command == "size":
        return size(lake_settings, storage_factory)
    return check_connection(args.access, lake_settings, storage_factory)


def run() -> None:
    sys.exit(main())
