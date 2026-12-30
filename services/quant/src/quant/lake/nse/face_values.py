"""What each new share cost in a rights issue: NSE's premium plus the share's face value that day.

NSE's notices give only the premium. The face value comes from, in this order: the next split
or consolidation after the issue (its value before), the last one before it (its value after),
NSE's latest market-cap file, and for a company gone since, the market-cap file of the ex-date
itself. That file is in the PR zips from about 2024. What none of them knows is for review.
"""

import csv
import io
import re
import zipfile
from collections import defaultdict
from collections.abc import Callable
from dataclasses import replace
from datetime import date
from typing import Final

from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake.nse.action_types import Action, ActionResult, ActionReview, Reason
from quant.lake.nse.constants import ACTION_SERIES
from quant.lake.nse.parse import ENCODING, UNREADABLE_ZIP
from quant.lake.nse.purpose_words import Kind

FaceValue = Callable[[Action], float | None]

NUMBER: Final = re.compile(r"\d+(?:\.\d+)?")
MEMBER_PREFIX: Final = "mcap"
SYMBOL, SERIES, FACE = "Symbol", "Series", "Face Value(Rs.)"
FACE_CHANGES: Final = (Kind.SPLIT, Kind.CONSOLIDATION)


def read_face_values(data: bytes, day: date) -> dict[str, float]:
    """Face value by ticker from `day`'s PR zip; empty when the zip has no market-cap file."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = [name for name in archive.namelist() if name.rpartition("/")[2].lower().startswith(MEMBER_PREFIX)]
            if not names:
                return {}
            text = archive.read(names[0]).decode(ENCODING)
        rows = csv.reader(io.StringIO(text))
        header = [name.strip() for name in next(rows, [])]
        symbol, series, face = header.index(SYMBOL), header.index(SERIES), header.index(FACE)
        shares = [row for row in rows if len(row) == len(header) and row[series].strip() in ACTION_SERIES]
        # One without a readable face value is left out: it matters only for rights, and then goes to review.
        return {row[symbol].strip(): float(row[face]) for row in shares if NUMBER.fullmatch(row[face].strip())}
    except (*UNREADABLE_ZIP, ValueError) as err:
        raise AppError(ErrorCode.NSE_FORMAT_UNKNOWN, f"market-cap file of {day}: {err}") from err


def price_rights(result: ActionResult, now: FaceValue, then: FaceValue) -> None:
    """Set every rights issue's price; `now` and `then` look up today's and that day's face value."""
    changes: dict[str, list[Action]] = defaultdict(list)
    for action in sorted(result.actions, key=lambda item: item.ex_date):
        if action.kind in FACE_CHANGES:
            changes[action.instrument_id].append(action)
    for position, action in enumerate(result.actions):
        if action.kind is not Kind.RIGHTS or action.issue_price is not None or action.premium is None:
            continue
        face = _from_splits(action, changes[action.instrument_id]) or now(action) or then(action)
        if face:
            result.actions[position] = replace(action, issue_price=round(action.premium + face, 4))
            continue
        detail = "the premium is known but not the face value, so not the price of the new shares"
        found = (action.symbol, action.instrument_id, action.ex_date, None, action.purpose, detail)
        result.reviews.append(ActionReview(Reason.NO_FACE_VALUE, *found))


def _from_splits(action: Action, changes: list[Action]) -> float | None:
    after = [change.face_before for change in changes if change.ex_date > action.ex_date]
    before = [change.face_after for change in changes if change.ex_date <= action.ex_date]
    return after[0] if after else before[-1] if before else None
