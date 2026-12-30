"""`lake` command: operational checks for the data lake.

uv run lake check-connection [--access read|write|both]
uv run lake size
uv run lake nse-probe [--date YYYY-MM-DD ...] [--parse] [--index]
uv run lake nse-link --from YYYY-MM-DD --to YYYY-MM-DD
uv run lake nse-holidays --from-year YYYY --to-year YYYY
uv run lake nse-backfill --from-year YYYY --to-year YYYY
uv run lake nse-update
"""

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
from quant.lake.cli_args import BOTH, build_parser, selected_years
from quant.lake.connection import CheckResult, Store, check_read_key, check_write_key
from quant.lake.constants import EXIT_FAILED, EXIT_OK, Market
from quant.lake.guards import SizeStatus, assess_size
from quant.lake.nse.backfill import (
    SessionsFor,
    combine_exit,
    latest_session,
    rebuild_and_link,
    refresh_benchmark,
    run_id_for,
    sessions_in_year,
)
from quant.lake.nse.download import NseDownloader, make_http_client
from quant.lake.nse.holidays import check_known_holidays
from quant.lake.nse.index_series import IndexFetch, index_fetch
from quant.lake.nse.linkcheck import link_check
from quant.lake.nse.overrides import load_overrides
from quant.lake.nse.probe import PROBE_DEFAULT_DAYS, Fetch, probe, probe_index, probe_index_list
from quant.lake.nse.update import Gate, check_latest
from quant.lake.settings import Access, LakeSettings
from quant.lake.storage import R2Storage, make_client
from quant.logs import configure_logging, get_logger


class SizedStore(Store, Protocol):
    def total_size(self, prefix: str = "") -> int: ...


StorageFactory = Callable[[LakeSettings, Access], SizedStore]
FetchFactory = Callable[[], AbstractContextManager[Fetch]]


@contextmanager
def build_fetch() -> Iterator[Fetch]:
    with make_http_client() as client:
        yield NseDownloader(client).fetch


@contextmanager
def build_index_fetch() -> Iterator[IndexFetch]:
    with make_http_client() as client:
        yield index_fetch(NseDownloader(client).post)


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
    with fetch_factory() as fetch, build_index_fetch() as index:
        now = datetime.now(UTC)
        verdict = Gate.GO if gate is None else _check_gate(lake, fetch, *gate)
        if gate is not None and verdict is Gate.BENCHMARK_BEHIND:
            return refresh_benchmark(gate[0], lake, index, run_id=run_id_for(now), now=now)
        if verdict is not Gate.GO:
            return EXIT_FAILED if verdict is None else EXIT_OK
        return rebuild_and_link(
            years, lake, fetch, now=now, sessions_for=sessions_for, overrides=overrides, index_fetch=index
        )


def _check_gate(lake: R2Storage, fetch: Fetch, latest: date, if_published: bool) -> Gate | None:
    """The gate's verdict (see nse/update.py); None when the check itself failed, already logged."""
    try:
        return check_latest(lake, fetch, latest, if_published=if_published)
    except AppError as err:
        get_logger().error(LogEvent.NSE_CLEAN_STOPPED, msg=err.detail, **{LogField.CODE: err.code.value})
        return None
    except Exception as err:  # a bug or a library failure: stop with a code and its traceback
        detail = f"update check failed: unexpected {type(err).__name__}: {err}"
        get_logger().error(
            LogEvent.NSE_CLEAN_STOPPED, msg=detail, exc_info=err, **{LogField.CODE: ErrorCode.INTERNAL.value}
        )
        return None


def _probe(days: Sequence[date], fetch_factory: FetchFactory, *, parse: bool, index: bool) -> int:
    with fetch_factory() as fetch:
        files = probe(days, fetch, parse=parse)
        if index:
            files = combine_exit(files, probe_index_list(fetch))
    if not index:
        return files
    with build_index_fetch() as index_site:
        return combine_exit(files, probe_index(index_site))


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
    parser = build_parser()
    args = parser.parse_args(argv)
    app = get_settings()
    configure_logging(app.log_level, json=app.log_json)
    if args.command in ("nse-backfill", "nse-update"):
        latest = latest_session()
        gate = (latest, args.if_published) if args.command == "nse-update" else None
        return _rebuild(selected_years(parser, args, latest), fetch_factory, lake_factory, sessions_for, gate)
    if args.command == "nse-holidays":
        latest = latest_session()
        years = selected_years(parser, args, latest)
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
        return _probe(args.dates or PROBE_DEFAULT_DAYS, fetch_factory, parse=args.parse, index=args.index)
    lake_settings = settings_factory()
    if args.command == "size":
        return size(lake_settings, storage_factory)
    return check_connection(args.access, lake_settings, storage_factory)


def run() -> None:
    sys.exit(main())
