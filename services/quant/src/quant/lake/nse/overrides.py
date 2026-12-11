"""The owner's decisions on instrument links the rules would not make (nse/overrides.toml).

Each [[link]] says "these listings are one company", with a reason. A listing is named by
its ticker and first trading day, plus its ISIN or series when that alone is ambiguous.
Keeping listings apart needs no entry: it is what the rules already do. The file holds
decisions, not market data, so it lives in git. Anything not exactly right is refused.
"""

import tomllib
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from importlib import resources
from typing import Any, Final

from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake.nse.constants import SHARE_SERIES
from quant.lake.nse.identity import Listing

OVERRIDES_FILE: Final = "overrides.toml"
LINK: Final = "link"
LINK_KEYS: Final = frozenset({"reason", "listings"})
REF_KEYS: Final = frozenset({"symbol", "first", "isin", "series"})
MIN_LISTINGS: Final = 2


@dataclass(frozen=True)
class ListingRef:
    symbol: str
    first: date
    isin: str | None = None
    series: str | None = None


@dataclass(frozen=True)
class LinkOverride:
    reason: str
    listings: tuple[ListingRef, ...]
    where: str = field(default="", compare=False)  # 'link 3 ("reason")': errors point back into the file


def _invalid(what: str) -> AppError:
    code = ErrorCode.LAKE_OVERRIDE_INVALID
    return AppError(code, f"{AppError(code).detail} ({OVERRIDES_FILE}: {what})")


def _text(raw: dict[str, Any], key: str, where: str) -> str | None:
    value = raw.get(key)
    if value is not None and not isinstance(value, str):
        raise _invalid(f"{where}: {key} must be text, not {value!r}")
    return value


def _first(value: Any, where: str) -> date:
    if isinstance(value, date):  # a bare TOML date: first = 2010-01-04
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    raise _invalid(f"{where}: first must be YYYY-MM-DD, not {value!r}")


def _ref(raw: Any, where: str) -> ListingRef:
    if not isinstance(raw, dict) or set(raw) - REF_KEYS or not {"symbol", "first"} <= set(raw):
        raise _invalid(f"{where}: each listing needs symbol and first (and may add isin or series)")
    _text(raw, "symbol", where)
    return ListingRef(
        str(raw["symbol"]), _first(raw["first"], where), _text(raw, "isin", where), _text(raw, "series", where)
    )


def _link(raw: Any, number: int) -> LinkOverride:
    where = f"link {number}"
    if not isinstance(raw, dict):
        raise _invalid(f"{where}: needs a reason and listings")
    if set(raw) != LINK_KEYS:
        extra, missing = sorted(set(raw) - LINK_KEYS), sorted(LINK_KEYS - set(raw))
        found = "; ".join(
            f"{label} {', '.join(keys)}" for label, keys in (("unexpected", extra), ("missing", missing)) if keys
        )
        raise _invalid(f"{where}: needs exactly a reason and listings ({found})")
    reason, listings = raw["reason"], raw["listings"]
    if not isinstance(reason, str) or not reason.strip():
        raise _invalid(f"{where}: the reason must say why")
    where = f'{where} ("{reason.strip()}")'
    if not isinstance(listings, list) or len(listings) < MIN_LISTINGS:
        raise _invalid(f"{where}: name at least two listings")
    return LinkOverride(reason.strip(), tuple(_ref(item, where) for item in listings), where)


def parse_overrides(text: str) -> list[LinkOverride]:
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as err:
        raise _invalid(f"not valid TOML ({err})") from err
    unknown = set(data) - {LINK}
    if unknown:
        raise _invalid(f"unknown section {', '.join(sorted(unknown))}; only [[link]] is understood")
    links = data.get(LINK, [])
    if not isinstance(links, list):
        raise _invalid("each link is its own [[link]] table; use [[link]], not [link]")
    return [_link(raw, number) for number, raw in enumerate(links, start=1)]


def load_overrides() -> list[LinkOverride]:
    """The overrides shipped with the code (src/quant/lake/nse/overrides.toml)."""
    try:
        text = resources.files(__package__).joinpath(OVERRIDES_FILE).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as err:
        raise _invalid(f"cannot read it ({type(err).__name__}: {err})") from err
    return parse_overrides(text)


def _matches(ref: ListingRef, item: Listing) -> bool:
    if (ref.symbol, ref.first) != (item.symbol, item.first):
        return False
    if ref.isin is not None and ref.isin != item.isin:
        return False
    if ref.series is None:
        return True
    return ref.series == item.series or (ref.series in SHARE_SERIES and item.series is None)


def resolve(ref: ListingRef, listings: Sequence[Listing], *, where: str = "") -> int:
    """The position of the one listing `ref` names; anything else is refused, naming what is there."""
    matches = [i for i, item in enumerate(listings) if _matches(ref, item)]
    if len(matches) == 1:
        return matches[0]
    if matches:
        found = f"{len(matches)} listings; add isin or series"
    else:
        firsts = sorted({str(item.first) for item in listings if item.symbol == ref.symbol})
        found = f"no listing; {ref.symbol} first traded {', '.join(firsts)}" if firsts else "no listing"
    raise _invalid(
        f"{where}: {ref.symbol} first traded {ref.first}: {found}"
        if where
        else f"{ref.symbol} first traded {ref.first}: {found}"
    )
