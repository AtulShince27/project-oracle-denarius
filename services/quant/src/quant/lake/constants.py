"""Lake layout, lifetimes, freshness and size limits (engineering standards, rule 9)."""

from datetime import date, time
from enum import StrEnum
from typing import Final


class Prefix(StrEnum):
    RAW = "raw/"
    CLEAN = "clean/"
    RESEARCH = "research/"
    SNAPSHOTS = "snapshots/"
    QUARANTINE = "quarantine/"
    TMP = "tmp/"
    RUNS = "runs/"


# Days each prefix is kept; None means forever. R2 lifecycle rules (set in the
# Cloudflare dashboard) and a bucket lock on raw/ enforce these; tests pin them.
LIFETIME_DAYS: Final[dict[Prefix, int | None]] = {
    Prefix.RAW: None,
    Prefix.CLEAN: None,
    Prefix.RESEARCH: None,
    Prefix.SNAPSHOTS: 30,
    Prefix.QUARANTINE: 30,
    Prefix.TMP: 1,
    Prefix.RUNS: None,
}
SNAPSHOTS_KEPT: Final = 3
SNAPSHOT_KEY_TEMPLATE: Final = Prefix.SNAPSHOTS + "{run_id}/{key}"

BYTES_PER_GB: Final = 1024**3
FREE_TIER_BYTES: Final = 10 * BYTES_PER_GB
SIZE_WARN_BYTES: Final = 7 * BYTES_PER_GB
SIZE_STOP_BYTES: Final = 9 * BYTES_PER_GB

FRESHNESS_WARN_SESSIONS: Final = 1
FRESHNESS_BLOCK_SESSIONS: Final = 3


class Market(StrEnum):
    INDIA = "IN"
    US = "US"


# exchange_calendars codes. NSE and BSE close on the same trading holidays,
# so the BSE calendar (XBOM) serves NSE too.
CALENDAR_CODE: Final[dict[Market, str]] = {Market.INDIA: "XBOM", Market.US: "XNYS"}
CALENDAR_START: Final = "2006-01-01"
FIRST_LAKE_YEAR: Final = date.fromisoformat(CALENDAR_START).year
# Sessions to look back when no data exists yet; any value above the block
# threshold marks the market stale.
NO_DATA_MISSED_SESSIONS: Final = 10_000

# Indian trading holidays beyond the calendar library's coverage, from NSE
# circulars. Source and as-of date per year. 2027: NSE circular not yet
# published as of 2026-12-11; add the dates when it is.
INDIA_EXTRA_HOLIDAYS: Final[frozenset[date]] = frozenset()
EXTRA_HOLIDAYS: Final[dict[Market, frozenset[date]]] = {Market.INDIA: INDIA_EXTRA_HOLIDAYS, Market.US: frozenset()}

# Corrections to the calendar library inside its coverage, where the exchange changed a
# holiday after the library's data was written. Found by the backfill (a 404 on a "session").
# 2013: NSE/BSE moved Muharram from 14 to 15 November on 13 November 2013
# (Business Standard, 2013-11-13: "Trading holiday now on Friday for Moharram").
INDIA_CALENDAR_SESSIONS_ADDED: Final[frozenset[date]] = frozenset({date(2013, 11, 14)})
INDIA_CALENDAR_SESSIONS_REMOVED: Final[frozenset[date]] = frozenset({date(2013, 11, 15)})
SESSIONS_ADDED: Final[dict[Market, frozenset[date]]] = {
    Market.INDIA: INDIA_CALENDAR_SESSIONS_ADDED,
    Market.US: frozenset(),
}
SESSIONS_REMOVED: Final[dict[Market, frozenset[date]]] = {
    Market.INDIA: INDIA_CALENDAR_SESSIONS_REMOVED,
    Market.US: frozenset(),
}

# Regular session close in each exchange's own timezone; used only past the
# calendar library's coverage. Source: NSE and NYSE trading hours.
SESSION_CLOSE: Final[dict[Market, tuple[str, time]]] = {
    Market.INDIA: ("Asia/Kolkata", time(15, 30)),
    Market.US: ("America/New_York", time(16, 0)),
}

R2_ENDPOINT_TEMPLATE: Final = "https://{account_id}.r2.cloudflarestorage.com"
R2_REGION: Final = "auto"
PROBE_KEY_TEMPLATE: Final = Prefix.TMP + "connection-check/{run_id}.txt"
PROBE_BODY: Final = b"oracle-denarius connection check"

# Process exit codes for the `lake` command.
EXIT_OK: Final = 0
EXIT_FAILED: Final = 1
