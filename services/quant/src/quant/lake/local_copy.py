"""A copy of the lake's clean files on this machine, so one stock's history is read in milliseconds.

`refresh()` asks R2 which version of each file it holds, downloads only the files that changed
(the rest are hard links to the copy before) and swaps the new set in as a whole. Queries
already reading keep the set they started with: the copy before is deleted one refresh later.

The nightly job writes prices first, then the instruments, then some minutes later the corporate
actions. A set taken in between would show a split as a crash, so a set is used only when it was
written in that order and its tables reach its newest price; until then the last complete copy
stays (`lake.copy.waiting`: info while the job runs, a warning once the copy is behind).
"""

import os
import shutil
import threading
import uuid
from collections.abc import Mapping
from datetime import UTC, date, datetime
from enum import StrEnum
from pathlib import Path

import pyarrow.compute as pc
import pyarrow.parquet as pq

from quant.constants.log_events import LogEvent, LogField
from quant.lake.calendars import missed_sessions
from quant.lake.constants import COPY_INCOMING, INDIA_UPDATE_GRACE, Market
from quant.lake.copy_folder import CopiedFile, Copy, described, open_newest, prune, report_damage, swap_in
from quant.lake.guards import Freshness, assess_freshness
from quant.lake.nse.action_table import through_of
from quant.lake.nse.constants import ACTIONS_KEY, ADJUSTED_FROM, CLEAN_PRICES_KEY_TEMPLATE, CLEAN_PRICES_PREFIX
from quant.lake.nse.instrument_table import HISTORY_KEY
from quant.lake.storage import LakeFile, R2Storage
from quant.logs import get_logger
from quant.timing import timed

FIRST_PRICES_KEY = CLEAN_PRICES_KEY_TEMPLATE.format(year=ADJUSTED_FROM.year)


class Refresh(StrEnum):
    UPDATED = "updated"
    UNCHANGED = "unchanged"
    WAITING = "waiting"  # the lake holds no complete newer set yet


class StoppedError(Exception):
    """The service is shutting down: the download was given up part-way, and the copy is as it was."""


def now() -> datetime:
    return datetime.now(UTC)


class LakeCopy:
    def __init__(self, store: R2Storage, folder: Path) -> None:
        self._store = store
        self._folder = folder
        # An incomplete set, not fetched again until the lake changes. It is known by when its files were
        # written, too: finishing a run can rewrite a table with the same bytes, which completes the set.
        self._refused: Mapping[str, LakeFile] | None = None
        self._stopping = threading.Event()
        self._current = open_newest(folder)

    @property
    def current(self) -> Copy | None:
        """The newest complete copy; None until the first one has arrived."""
        return self._current

    def stop(self) -> None:
        """Give up a running download after the file it is on; the next refresh raises StoppedError."""
        self._stopping.set()

    def refresh(self) -> Refresh:
        """Bring the copy up to date with the lake; a lake error raises and leaves the copy as it was."""
        self._drop_if_damaged()
        listed = self._listed()
        if self._current is not None and described(listed) == self._current.files:
            get_logger().debug(LogEvent.LAKE_COPY_UNCHANGED, msg=f"The local copy is current ({self._current.through})")
            return Refresh.UNCHANGED
        if listed == self._refused:
            get_logger().debug(LogEvent.LAKE_COPY_UNCHANGED, msg="The lake is still part-way through its update")
            return Refresh.WAITING
        if reason := _out_of_order(listed):
            return self._wait(listed, reason)
        incoming = self._folder / f"{COPY_INCOMING}{uuid.uuid4().hex}"
        try:
            return self._replace(incoming, listed)
        finally:
            shutil.rmtree(incoming, ignore_errors=True)  # gone already when it was swapped in

    def _drop_if_damaged(self) -> None:
        if self._current is not None and (damage := self._current.damage()):
            report_damage(self._current.root, f"no longer whole: {', '.join(damage)}")
            self._current = None

    def _listed(self) -> dict[str, LakeFile]:
        """Every file the app reads: prices from the adjusted history's first year, and the two tables."""
        prices = {
            file.key: file for file in self._store.list_files(CLEAN_PRICES_PREFIX) if file.key >= FIRST_PRICES_KEY
        }
        tables = {file.key: file for key in (HISTORY_KEY, ACTIONS_KEY) for file in self._store.list_files(key)}
        return prices | tables

    def _replace(self, incoming: Path, listed: dict[str, LakeFile]) -> Refresh:
        wanted = described(listed)
        with timed(LogEvent.LAKE_COPY_FETCHED, "Download the lake files that changed"):
            fetched = self._gather(incoming, wanted)
        through = _newest(max(key for key in wanted if key.startswith(CLEAN_PRICES_PREFIX)), "date", incoming)
        if reason := _behind(incoming, through):
            return self._wait(listed, reason)
        before = self._current
        self._current = swap_in(self._folder, incoming, wanted, through)
        self._refused = None
        get_logger().info(
            LogEvent.LAKE_COPY_UPDATED,
            msg=f"The local copy now reaches {through}: {fetched} of {len(wanted)} files downloaded",
            **{LogField.DAY: through.isoformat(), LogField.ROWS: fetched},
        )
        prune(self._folder, keep={copy.root for copy in (before, self._current) if copy})
        return Refresh.UPDATED

    def _gather(self, incoming: Path, wanted: dict[str, CopiedFile]) -> int:
        """Fill `incoming`: from the current copy where it has that version, else a download. Returns the downloads."""
        fetched = 0
        for key, file in wanted.items():
            if self._stopping.is_set():
                raise StoppedError
            target = incoming / key
            target.parent.mkdir(parents=True, exist_ok=True)
            if self._current is not None and self._current.files.get(key) == file:
                _link(self._current.locate(key), target)
            else:
                target.write_bytes(self._store.get_bytes(key, version=file.version))
                fetched += 1
        return fetched

    def _wait(self, listed: dict[str, LakeFile], reason: str) -> Refresh:
        self._refused = listed
        kept = f"keeping the copy to {self._current.through}" if self._current else "there is no copy yet"
        log = get_logger().info if self._is_fresh() else get_logger().warning
        log(
            LogEvent.LAKE_COPY_WAITING,
            msg=f"The lake has no complete newer set: {reason}; {kept}",
            **{LogField.REASON: reason},
        )
        return Refresh.WAITING

    def _is_fresh(self) -> bool:
        if self._current is None:
            return False
        missed = missed_sessions(Market.INDIA, self._current.through, now() - INDIA_UPDATE_GRACE)
        return assess_freshness(missed) is Freshness.FRESH


def _link(source: str, target: Path) -> None:
    """A hard link takes no space; a disk that has none (exFAT, some network drives) gets a plain copy."""
    try:
        os.link(source, target)
    except OSError:
        shutil.copyfile(source, target)


def _out_of_order(listed: Mapping[str, LakeFile]) -> str | None:
    """Why this set is a half-finished run: a table missing, or older than what it is built from.

    Dates alone would not show it: a rebuild of a day the lake already holds moves none of them.
    """
    prices = [file.written for key, file in listed.items() if key.startswith(CLEAN_PRICES_PREFIX)]
    history, actions = listed.get(HISTORY_KEY), listed.get(ACTIONS_KEY)
    if not prices or history is None or actions is None:
        there = {CLEAN_PRICES_PREFIX: prices, HISTORY_KEY: history, ACTIONS_KEY: actions}
        return f"nothing yet at {', '.join(key for key, found in there.items() if not found)}"
    if history.written < max(prices):
        return "the prices were rewritten after the instruments history"
    if actions.written < history.written:
        return "the instruments history was rewritten after the corporate actions"
    return None


def _behind(root: Path, through: date) -> str | None:
    """Why this set must not be used: a table that does not reach the newest price."""
    instruments = _newest(HISTORY_KEY, "valid_to", root)
    if instruments < through:
        return f"prices reach {through}, the instruments history only {instruments}"
    actions = through_of((root / ACTIONS_KEY).read_bytes())
    if actions is None or actions < through:
        return f"prices reach {through}, the corporate actions only {actions}"
    return None


def _newest(key: str, column: str, root: Path) -> date:
    newest = pc.max(pq.read_table(root / key, columns=[column])[column]).as_py()
    return newest if isinstance(newest, date) else date.min
