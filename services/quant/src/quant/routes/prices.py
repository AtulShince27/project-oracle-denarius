"""Adjusted NSE share prices for the API."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Path, Query, Request
from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from quant.constants.errors import ErrorCode
from quant.constants.http import NSE_TICKER_PATTERN, Routes
from quant.errors import AppError
from quant.lake.copy_folder import Copy
from quant.lake.guards import Freshness
from quant.lake.price_history import read_history

router = APIRouter()


class CamelModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, from_attributes=True)


class BarOut(CamelModel):
    date: date
    open: float | None
    high: float | None
    low: float | None
    close: float
    volume: float | None
    total_return_close: float


class PricesOut(CamelModel):
    symbol: str
    instrument_id: str
    as_of: date
    missed_sessions: int
    freshness: Freshness
    bars: list[BarOut]


def _current_copy(request: Request) -> Copy:
    held = request.app.state.lake_copy
    copy: Copy | None = held.current if held is not None else None
    if copy is None:
        raise AppError(ErrorCode.LAKE_COPY_NOT_READY)
    return copy


@router.get(Routes.PRICES, response_model=PricesOut)
def prices(
    request: Request,
    symbol: Annotated[str, Path(pattern=NSE_TICKER_PATTERN)],
    first: Annotated[date | None, Query(alias="from")] = None,
) -> PricesOut:
    """Not async on purpose: FastAPI runs it in a worker thread, so a read never blocks other requests."""
    found = read_history(_current_copy(request), symbol, first)
    return PricesOut(
        symbol=found.symbol,
        instrument_id=found.instrument_id,
        as_of=found.as_of,
        missed_sessions=found.missed,
        freshness=found.freshness,
        bars=[BarOut.model_validate(bar) for bar in found.bars],
    )
