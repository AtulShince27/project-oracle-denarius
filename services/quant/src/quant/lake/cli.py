"""`lake` command: operational checks for the data lake.

uv run lake check-connection [--access read|write|both]
uv run lake size
"""

import argparse
import sys
import uuid
from collections.abc import Callable, Sequence
from typing import Protocol

from quant.config import get_settings
from quant.constants.log_events import LogEvent, LogField
from quant.errors import AppError
from quant.lake.connection import CheckResult, Store, check_read_key, check_write_key
from quant.lake.guards import SizeStatus, assess_size
from quant.lake.settings import Access, LakeSettings
from quant.lake.storage import R2Storage, make_client
from quant.logs import configure_logging, get_logger

BOTH = "both"
EXIT_OK = 0
EXIT_FAILED = 1


class SizedStore(Store, Protocol):
    def total_size(self, prefix: str = "") -> int: ...


StorageFactory = Callable[[LakeSettings, Access], SizedStore]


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
    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    storage_factory: StorageFactory = build_storage,
    settings_factory: Callable[[], LakeSettings] = LakeSettings,
) -> int:
    args = _parser().parse_args(argv)
    app = get_settings()
    configure_logging(app.log_level, json=app.log_json)
    lake_settings = settings_factory()
    if args.command == "size":
        return size(lake_settings, storage_factory)
    return check_connection(args.access, lake_settings, storage_factory)


def run() -> None:
    sys.exit(main())
