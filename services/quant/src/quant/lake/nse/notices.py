"""Read the corporate-actions file (Bc) inside one day's PR zip.

Every day's file repeats the actions still to come, and NSE corrects or withdraws them until
the ex-date. So a notice is taken from the file of its own ex-date (or, when that day had no
session, the last session's file before it), and its last wording is what happened.

One that only the ex-date's own file leaves out happened too (`dropped`). While India moved to
next-day settlement (mostly September 2022 to October 2023) NSE left out actions whose record date
was the ex-date itself. Tested on prices (2026-12-30): of 104 such splits and bonuses with a price,
all but the two NSE had moved to a later date happened; of 37 left out earlier, only two did.
Those two are for the check on unexplained price moves to find.

A few notices have no ex-date (mostly mergers, capital reductions and consolidations, when the
old shares stop trading). They are kept with their record date, for review.
"""

import csv
import io
import re
import zipfile
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from typing import Final

from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake.nse.constants import ACTION_SERIES
from quant.lake.nse.parse import ENCODING, UNREADABLE_ZIP
from quant.lake.nse.purpose_words import Kind
from quant.lake.nse.purposes import classify

COLUMNS: Final = [
    "SERIES", "SYMBOL", "SECURITY", "RECORD_DT", "BC_STRT_DT", "BC_END_DT", "EX_DT", "ND_STRT_DT", "ND_END_DT",
    "PURPOSE",
]  # fmt: skip
SERIES, SYMBOL, SECURITY = 0, 1, 2
DATE_COLUMNS: Final = 6
RECORD, CLOSURE_START, _, EX = range(4)  # positions within the six date columns
MEMBER_NAME: Final = re.compile(r"(?:.*/)?bc\d+\.csv", re.IGNORECASE)
DATE_FORMATS: Final = ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y")
BLANKS: Final = frozenset({"", "-"})


@dataclass(frozen=True)
class Notice:
    symbol: str
    series: str
    ex_date: date | None
    record_date: date | None  # the book closure's first day when NSE gives no record date
    file_day: date  # the session whose PR file it was read from
    purpose: str
    stood: bool = False  # without an ex-date only: still listed when its record date came


def read_notices(data: bytes, day: date) -> list[Notice] | None:
    """Every share notice in `day`'s file; None when NSE's file has no rows (as on 2022-01-10)."""
    text = _member_text(data, day)
    if not text.strip():
        return None
    notices: list[Notice] = []
    rows = 0
    for number, fields in enumerate(csv.reader(io.StringIO(text), quoting=csv.QUOTE_NONE), start=1):
        if number == 1:
            if [name.strip().upper() for name in fields] != COLUMNS:
                raise _unknown(day, f"unexpected columns {fields}")
            continue
        rows += bool(fields)
        if fields and fields[SERIES].strip() in ACTION_SERIES:
            notices.append(_notice(fields, day, number))
    return notices if rows else None  # a real file always lists something; the smallest has 25 rows


def due(notices: list[Notice], day: date, next_session: date) -> list[Notice]:
    """The notices whose ex-date is `day` or falls before `next_session`, and those without an ex-date."""
    return [item for item in notices if item.ex_date is None or day <= item.ex_date < next_session]


def dropped(notices: list[Notice], before: list[Notice], day: date, next_session: date) -> list[Notice]:
    """Notices due on `day` that the session `before` listed and `day`'s own `notices` leave out.

    A share's notices for one date are compared by kind: a bonus is not left out when NSE reworded
    it, but it is when only the meeting is still listed. An unclear notice may stand for any kind.
    """
    listed: dict[tuple[str, date | None], set[Kind | None]] = defaultdict(set)
    for item in notices:
        listed[(item.symbol, item.ex_date)] |= _kinds(item)
    found = []
    for item in before:
        if item.ex_date is None or not day <= item.ex_date < next_session:
            continue
        now, then = listed[(item.symbol, item.ex_date)], _kinds(item)
        if then and None not in now and not then & now and (None not in then or not now):
            found.append(item)
    return found


def _kinds(item: Notice) -> set[Kind | None]:
    """The kinds of action a notice names; None stands for one that could not be read."""
    reading = classify(item.purpose)
    kinds: set[Kind | None] = {effect.kind for effect in reading.effects}
    return kinds | {None} if reading.problem else kinds


def _member_text(data: bytes, day: date) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            members = [name for name in archive.namelist() if MEMBER_NAME.fullmatch(name)]
            if len(members) != 1:
                raise _unknown(day, f"{len(members) or 'no'} corporate-actions file{'s' * (len(members) > 1)} inside")
            return archive.read(members[0]).decode(ENCODING)
    except UNREADABLE_ZIP as err:
        raise _unknown(day, f"could not be read ({err})") from err


def _notice(fields: list[str], day: date, line: int) -> Notice:
    """One row; a comma inside the company name or the purpose must not shift the columns."""
    for start in range(SECURITY + 1, len(fields) - DATE_COLUMNS):
        try:
            dates = [_date(text) for text in fields[start : start + DATE_COLUMNS]]
        except ValueError:
            continue
        return Notice(
            symbol=fields[SYMBOL].strip(),
            series=fields[SERIES].strip(),
            ex_date=dates[EX],
            record_date=dates[RECORD] or dates[CLOSURE_START],
            file_day=day,
            purpose=",".join(fields[start + DATE_COLUMNS :]).strip(),
        )
    raise _unknown(day, f"line {line} has no readable dates: {','.join(fields)}")


def _date(text: str) -> date | None:
    text = text.strip()
    if text in BLANKS:
        return None
    for style in DATE_FORMATS:
        try:
            return datetime.strptime(text, style).date()
        except ValueError:
            continue
    raise ValueError(text)


def _unknown(day: date, problem: str) -> AppError:
    return AppError(ErrorCode.NSE_FORMAT_UNKNOWN, f"PR file of {day}: {problem}")
