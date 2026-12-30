"""Read nse/index_changes.toml: the Nifty 50 on its first day here, and every change since.

The file is a list of published dates and names, each with its source, so it lives in git.
Anything malformed is refused with the entry's position.
"""

import tomllib
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from importlib import resources
from typing import Any, Final

from quant.constants.errors import ErrorCode
from quant.errors import AppError

CHANGES_FILE: Final = "index_changes.toml"
TOP_KEYS: Final = frozenset({"start", "members", "change"})
NEEDED_KEYS: Final = frozenset({"date", "out", "in", "source"})
SIZE: Final = "size"  # only when a change leaves the index with other than its usual number of members
INDEX_SIZE: Final = 50
LINK_START: Final = "https://"


@dataclass(frozen=True)
class IndexChange:
    day: date  # the first session it counts for
    out: tuple[str, ...]
    into: tuple[str, ...]
    source: str
    size: int = INDEX_SIZE  # members once it is done


@dataclass(frozen=True)
class IndexList:
    start: date
    members: tuple[str, ...]
    changes: tuple[IndexChange, ...]


def members_error(what: str) -> AppError:
    code = ErrorCode.INDEX_MEMBERS_INVALID
    return AppError(code, f"{AppError(code).detail} ({CHANGES_FILE}: {what})")


def _day(value: Any, where: str) -> date:
    if not isinstance(value, date):
        raise members_error(f"{where} must be a date like 2015-06-01, not {value!r}")
    return value


def _symbols(value: Any, where: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not value or not all(isinstance(item, str) and item for item in value):
        raise members_error(f"{where} must be a list of tickers, not {value!r}")
    if len(set(value)) != len(value):
        raise members_error(f"{where} names a ticker twice")
    return tuple(value)


def _change(raw: Any, where: str) -> IndexChange:
    if not isinstance(raw, dict) or not NEEDED_KEYS <= set(raw) <= NEEDED_KEYS | {SIZE}:
        raise members_error(f"{where} needs exactly date, out, in and source (and may add size)")
    source, size = raw["source"], raw.get(SIZE, INDEX_SIZE)
    if not isinstance(source, str) or not source.startswith(LINK_START):
        raise members_error(f"{where}: source must be a link to the notice")
    if not isinstance(size, int):
        raise members_error(f"{where}: size must be a number, not {size!r}")
    out, into = _symbols(raw["out"], f"{where}: out"), _symbols(raw["in"], f"{where}: in")
    return IndexChange(_day(raw["date"], f"{where}: date"), out, into, source, size)


def _in_order(start: date, changes: Sequence[IndexChange]) -> None:
    previous = start
    for change in changes:
        if change.day <= previous:
            raise members_error(f"the change of {change.day} is out of order: it comes after {previous}")
        previous = change.day


def parse_index_changes(text: str) -> IndexList:
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as err:
        raise members_error(f"not valid TOML ({err})") from err
    if unknown := set(data) - TOP_KEYS:
        raise members_error(f"unknown section {', '.join(sorted(unknown))}")
    raw = data.get("change", [])
    changes = tuple(_change(item, f"change {number}") for number, item in enumerate(raw, start=1))
    index = IndexList(_day(data.get("start"), "start"), _symbols(data.get("members"), "members"), changes)
    _in_order(index.start, changes)
    return index


def load_index_changes() -> IndexList:
    """The list shipped with the code."""
    try:
        text = resources.files(__package__).joinpath(CHANGES_FILE).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as err:
        raise members_error(f"cannot read it ({type(err).__name__}: {err})") from err
    return parse_index_changes(text)
