"""The `lake` command's arguments, and which years a rebuild covers."""

import argparse
from datetime import date

from quant.lake.constants import FIRST_LAKE_YEAR
from quant.lake.nse.backfill import update_years
from quant.lake.settings import Access

BOTH = "both"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="lake", description="Oracle Denarius data lake checks")
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check-connection", help="prove each R2 key has exactly its intended access")
    check.add_argument("--access", choices=[Access.READ.value, Access.WRITE.value, BOTH], default=BOTH)
    commands.add_parser("size", help="measure the bucket against the 7 GB warn and 9 GB stop limits")
    nse = commands.add_parser("nse-probe", help="check this machine can download NSE's daily files (writes nothing)")
    nse.add_argument("--date", dest="dates", action="append", type=date.fromisoformat, metavar="YYYY-MM-DD")
    nse.add_argument("--parse", action="store_true", help="also read each file and report its row count")
    nse.add_argument("--index", action="store_true", help="also ask NSE Indices for a few days of the Nifty 50")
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


def selected_years(parser: argparse.ArgumentParser, args: argparse.Namespace, latest: date) -> list[int]:
    if args.command == "nse-update":
        return update_years(latest)
    first, last = args.first_year, args.last_year
    if first > last:
        parser.error("--from-year must not be after --to-year")
    if first < FIRST_LAKE_YEAR or last > latest.year:
        parser.error(f"years must lie between {FIRST_LAKE_YEAR} and {latest.year}")
    years: list[int] = list(range(first, last + 1))
    return years
