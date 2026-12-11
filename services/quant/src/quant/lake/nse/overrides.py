"""The owner's decisions on instrument links the rules would not make (nse/overrides.toml).

Each [[link]] says "these listings are one company", with a reason. A listing is named by
its ticker and first trading day, plus its ISIN or series when that alone is ambiguous.
Keeping listings apart needs no entry: it is what the rules already do. The file holds
decisions, not market data, so it lives in git. Anything not exactly right is refused.
"""

import tomllib
from collections.abc import Sequence
from dataclasses import dataclass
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


def _invalid(what: str) -> AppError:
    code = ErrorCode.LAKE_OVERRIDE_INVALID
    return AppError(code, f"{AppError(code).detail} ({OVERRIDES_FILE}: {what})")


def _ref(raw: Any, where: str) -> ListingRef:
    if not isinstance(raw, dict) or set(raw) - REF_KEYS or not {"symbol", "first"} <= set(raw):
        raise _invalid(f"{where}: each listing needs symbol and first (and may add isin or series)")
    try:
        first = date.fromisoformat(str(raw["first"]))
    except ValueError as err:
        raise _invalid(f"{where}: first must be YYYY-MM-DD, not '{raw['first']}'") from err
    return ListingRef(str(raw["symbol"]), first, raw.get("isin"), raw.get("series"))


def _link(raw: Any, number: int) -> LinkOverride:
    where = f"link {number}"
    if not isinstance(raw, dict) or set(raw) != LINK_KEYS:
        raise _invalid(f"{where}: needs exactly a reason and listings")
    reason, listings = raw["reason"], raw["listings"]
    if not isinstance(reason, str) or not reason.strip():
        raise _invalid(f"{where}: the reason must say why")
    if not isinstance(listings, list) or len(listings) < MIN_LISTINGS:
        raise _invalid(f"{where}: name at least two listings")
    return LinkOverride(reason.strip(), tuple(_ref(item, where) for item in listings))


def parse_overrides(text: str) -> list[LinkOverride]:
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as err:
        raise _invalid(f"not valid TOML ({err})") from err
    unknown = set(data) - {LINK}
    if unknown:
        raise _invalid(f"unknown section {', '.join(sorted(unknown))}; only [[link]] is understood")
    return [_link(raw, number) for number, raw in enumerate(data.get(LINK, []), start=1)]


def load_overrides() -> list[LinkOverride]:
    """The overrides shipped with the code (src/quant/lake/nse/overrides.toml)."""
    return parse_overrides(resources.files(__package__).joinpath(OVERRIDES_FILE).read_text(encoding="utf-8"))


def _matches(ref: ListingRef, item: Listing) -> bool:
    if (ref.symbol, ref.first) != (item.symbol, item.first):
        return False
    if ref.isin is not None and ref.isin != item.isin:
        return False
    if ref.series is None:
        return True
    return ref.series == item.series or (ref.series in SHARE_SERIES and item.series is None)


def resolve(ref: ListingRef, listings: Sequence[Listing]) -> int:
    """The position of the one listing `ref` names; anything else is refused."""
    matches = [i for i, item in enumerate(listings) if _matches(ref, item)]
    if len(matches) != 1:
        found = "no listing" if not matches else f"{len(matches)} listings; add isin or series"
        raise _invalid(f"{ref.symbol} first traded {ref.first}: {found}")
    return matches[0]
