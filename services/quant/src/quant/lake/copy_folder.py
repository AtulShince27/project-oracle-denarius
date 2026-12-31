"""The copies of the lake on this machine's disk: `copy-000001/`, `copy-000002/`...

Each folder holds the lake's files under their own keys and a manifest saying which version of
each file it is, and how large. A copy is trusted only while every file is there at its full
size: a power cut can leave a file's name without its contents.
"""

import json
import shutil
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from quant.constants.log_events import LogEvent, LogField
from quant.lake.constants import COPY_FOLDER_TEMPLATE, COPY_INCOMING, COPY_MANIFEST, COPY_PREFIX
from quant.lake.storage import LakeFile
from quant.logs import get_logger


@dataclass(frozen=True)
class CopiedFile:
    version: str  # what R2 called these bytes
    size: int


@dataclass(frozen=True)
class Copy:
    """One complete set of files. `through` is the newest session its prices hold."""

    root: Path
    through: date
    files: Mapping[str, CopiedFile]

    def locate(self, key: str) -> str:
        """Where a lake key (or a glob of keys) is on this machine."""
        return str(self.root / key)

    def damage(self) -> list[str]:
        """The files that are gone or not at their full size."""
        return [key for key, file in self.files.items() if _size(self.root / key) != file.size]


def described(files: Mapping[str, LakeFile]) -> dict[str, CopiedFile]:
    return {key: CopiedFile(file.version, file.size) for key, file in files.items()}


def swap_in(folder: Path, incoming: Path, files: Mapping[str, CopiedFile], through: date) -> Copy:
    """Turn a finished download into the next copy; the rename makes it appear as a whole."""
    saved = {key: [file.version, file.size] for key, file in files.items()}
    (incoming / COPY_MANIFEST).write_text(json.dumps({"through": through.isoformat(), "files": saved}))
    number = max((_number(path) for path in _copies(folder)), default=0) + 1
    return Copy(incoming.rename(folder / COPY_FOLDER_TEMPLATE.format(number=number)), through, files)


def open_newest(folder: Path) -> Copy | None:
    """The newest copy an earlier run of the service left whole."""
    for root in reversed(_copies(folder)):
        try:
            saved = json.loads((root / COPY_MANIFEST).read_text())
            files = {key: CopiedFile(version, size) for key, (version, size) in saved["files"].items()}
            copy = Copy(root, date.fromisoformat(saved["through"]), files)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as err:
            report_damage(root, f"its manifest cannot be read ({type(err).__name__})")
            continue
        if damage := copy.damage():
            report_damage(root, f"not whole: {', '.join(damage)}")
            continue
        get_logger().info(
            LogEvent.LAKE_COPY_OPENED,
            msg=f"Using the saved copy of the lake, to {copy.through}",
            **{LogField.DAY: copy.through.isoformat()},
        )
        return copy
    return None


def report_damage(root: Path, reason: str) -> None:
    get_logger().warning(
        LogEvent.LAKE_COPY_UNREADABLE,
        msg=f"The local copy {root.name} is not used and will be fetched again: {reason}",
        **{LogField.REASON: reason},
    )


def prune(folder: Path, keep: set[Path]) -> None:
    """Delete every copy but those in `keep`, and downloads a crash cut short; nothing else is touched."""
    for path in [*_copies(folder), *folder.glob(f"{COPY_INCOMING}*")]:
        if path not in keep:
            shutil.rmtree(path, ignore_errors=True)


def _copies(folder: Path) -> list[Path]:
    """The copies in `folder`, oldest first."""
    found = [path for path in folder.glob(f"{COPY_PREFIX}*") if path.name.removeprefix(COPY_PREFIX).isdigit()]
    return sorted(found, key=_number)


def _number(path: Path) -> int:
    return int(path.name.removeprefix(COPY_PREFIX))


def _size(path: Path) -> int | None:
    try:
        return path.stat().st_size
    except OSError:
        return None
