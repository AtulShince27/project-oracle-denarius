"""A copy of the lake's clean files on this machine, so one stock's history is read in milliseconds.

`refresh()` asks R2 which version of each file it holds, downloads only the files that changed
(the rest are hard links to the copy before) and swaps the new set in as a whole. Queries
already reading keep the set they started with: the copy before is deleted one refresh later.

The nightly job writes prices first and the corporate actions some minutes later. A set taken in
between would show a split as a crash, so a set is used only when its instruments and its actions
reach its newest price; until then the last complete copy stays (`lake.copy.waiting`).
"""

import json
import os
import shutil
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from pathlib import Path

import pyarrow.compute as pc
import pyarrow.parquet as pq

from quant.constants.log_events import LogEvent, LogField
from quant.lake.constants import COPIES_KEPT, COPY_FOLDER_TEMPLATE, COPY_INCOMING, COPY_MANIFEST, COPY_PREFIX
from quant.lake.nse.action_table import through_of
from quant.lake.nse.constants import ACTIONS_KEY, ADJUSTED_FROM, CLEAN_PRICES_KEY_TEMPLATE, CLEAN_PRICES_PREFIX
from quant.lake.nse.instrument_table import HISTORY_KEY
from quant.lake.storage import R2Storage
from quant.logs import get_logger
from quant.timing import timed

FIRST_PRICES_KEY = CLEAN_PRICES_KEY_TEMPLATE.format(year=ADJUSTED_FROM.year)
TABLES = (HISTORY_KEY, ACTIONS_KEY)


class Refresh(StrEnum):
    UPDATED = "updated"
    UNCHANGED = "unchanged"
    WAITING = "waiting"  # the lake holds no complete newer set yet


@dataclass(frozen=True)
class Copy:
    """One complete set of files. `through` is the newest session its prices hold."""

    root: Path
    through: date
    versions: Mapping[str, str]  # lake key -> the version R2 gave it

    def locate(self, key: str) -> str:
        """Where a lake key (or a glob of keys) is on this machine."""
        return str(self.root / key)


class LakeCopy:
    def __init__(self, store: R2Storage, folder: Path) -> None:
        self._store = store
        self._folder = folder
        self._refused: Mapping[str, str] = {}  # a set found incomplete; not downloaded again until it changes
        self._current = _newest_on_disk(folder)

    @property
    def current(self) -> Copy | None:
        """The newest complete copy; None until the first one has arrived."""
        return self._current

    def refresh(self) -> Refresh:
        """Bring the copy up to date with the lake; a lake error raises and leaves the copy as it was."""
        wanted = self._wanted()
        if self._current is not None and wanted == self._current.versions:
            get_logger().debug(LogEvent.LAKE_COPY_UNCHANGED, msg=f"The local copy is current ({self._current.through})")
            return Refresh.UNCHANGED
        if wanted == self._refused:
            get_logger().debug(LogEvent.LAKE_COPY_UNCHANGED, msg="The lake is still part-way through its update")
            return Refresh.WAITING
        incoming = self._folder / f"{COPY_INCOMING}{uuid.uuid4().hex}"
        try:
            return self._replace(incoming, wanted)
        finally:
            shutil.rmtree(incoming, ignore_errors=True)  # gone already when it was swapped in

    def _wanted(self) -> dict[str, str]:
        """The version of every file the app reads: prices from the adjusted history's first year, and its tables."""
        prices = {key: tag for key, tag in self._store.list_versions(CLEAN_PRICES_PREFIX) if key >= FIRST_PRICES_KEY}
        tables = {key: tag for table in TABLES for key, tag in self._store.list_versions(table)}
        return prices | tables

    def _replace(self, incoming: Path, wanted: dict[str, str]) -> Refresh:
        behind = [key for key in TABLES if key not in wanted]
        if not any(key.startswith(CLEAN_PRICES_PREFIX) for key in wanted):
            behind.append(CLEAN_PRICES_PREFIX)
        if behind:
            return self._wait(wanted, f"the lake has no {', '.join(behind)} yet")
        with timed(LogEvent.LAKE_COPY_FETCHED, "Download the lake files that changed"):
            fetched = self._gather(incoming, wanted)
        through = _newest(max(key for key in wanted if key.startswith(CLEAN_PRICES_PREFIX)), "date", incoming)
        reason = _incomplete(incoming, through)
        if reason:
            return self._wait(wanted, reason)
        self._current = self._swap_in(incoming, wanted, through)
        self._refused = {}
        get_logger().info(
            LogEvent.LAKE_COPY_UPDATED,
            msg=f"The local copy now reaches {through}: {fetched} of {len(wanted)} files downloaded",
            **{LogField.DAY: through.isoformat(), LogField.ROWS: fetched},
        )
        self._prune()
        return Refresh.UPDATED

    def _gather(self, incoming: Path, wanted: dict[str, str]) -> int:
        """Fill `incoming`: a link where the current copy has that version, else a download. Returns the downloads."""
        fetched = 0
        for key, version in wanted.items():
            target = incoming / key
            target.parent.mkdir(parents=True, exist_ok=True)
            if self._current is not None and self._current.versions.get(key) == version:
                os.link(self._current.locate(key), target)
            else:
                target.write_bytes(self._store.get_bytes(key, version=version))
                fetched += 1
        return fetched

    def _swap_in(self, incoming: Path, versions: dict[str, str], through: date) -> Copy:
        (incoming / COPY_MANIFEST).write_text(json.dumps({"through": through.isoformat(), "versions": versions}))
        number = max((_number(path) for path in _copies(self._folder)), default=0) + 1
        root = incoming.rename(self._folder / COPY_FOLDER_TEMPLATE.format(number=number))
        return Copy(root, through, versions)

    def _wait(self, wanted: dict[str, str], reason: str) -> Refresh:
        self._refused = wanted
        kept = f"keeping the copy to {self._current.through}" if self._current else "there is no copy yet"
        get_logger().info(
            LogEvent.LAKE_COPY_WAITING,
            msg=f"The lake is part-way through an update: {reason}; {kept}",
            **{LogField.REASON: reason},
        )
        return Refresh.WAITING

    def _prune(self) -> None:
        """Delete older copies and downloads a crash left behind; nothing else in the folder is touched."""
        for path in [*_copies(self._folder)[:-COPIES_KEPT], *self._folder.glob(f"{COPY_INCOMING}*")]:
            shutil.rmtree(path, ignore_errors=True)


def _incomplete(root: Path, through: date) -> str | None:
    """Why this set must not be used: a table that does not reach the newest price yet."""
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


def _number(path: Path) -> int:
    return int(path.name.removeprefix(COPY_PREFIX))


def _copies(folder: Path) -> list[Path]:
    """The copies in `folder`, oldest first."""
    found = [path for path in folder.glob(f"{COPY_PREFIX}*") if path.name.removeprefix(COPY_PREFIX).isdigit()]
    return sorted(found, key=_number)


def _newest_on_disk(folder: Path) -> Copy | None:
    """The copy the last run of the service left, if it is whole."""
    for root in reversed(_copies(folder)):
        try:
            saved = json.loads((root / COPY_MANIFEST).read_text())
            copy = Copy(root, date.fromisoformat(saved["through"]), saved["versions"])
            gone = [key for key in copy.versions if not (root / key).is_file()]
            if gone:
                raise FileNotFoundError(", ".join(gone))
        except (OSError, ValueError, KeyError, TypeError) as err:
            get_logger().warning(
                LogEvent.LAKE_COPY_UNREADABLE,
                msg=f"The saved copy {root.name} is not whole and will be fetched again: {err}",
                **{LogField.REASON: type(err).__name__},
            )
            continue
        get_logger().info(
            LogEvent.LAKE_COPY_OPENED,
            msg=f"Using the saved copy of the lake, to {copy.through}",
            **{LogField.DAY: copy.through.isoformat()},
        )
        return copy
    return None
