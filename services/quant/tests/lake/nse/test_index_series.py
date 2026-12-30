"""Reading and asking for NSE Indices' price and total-return series."""

import json
from datetime import date

import pytest

from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake.nse.index_series import Series, index_fetch, parse_series
from tests.lake.nse.index_site import IndexSite, Row, price_row, total_return_row

MON, TUE = date(2015, 3, 9), date(2015, 3, 10)


def body(*rows: Row) -> bytes:
    return json.dumps(list(rows)).encode()


def test_price_rows_give_open_high_low_and_close_by_day() -> None:
    parsed = parse_series(Series.PRICE, IndexSite()(Series.PRICE, MON, TUE))
    assert list(parsed) == [MON, TUE]
    assert set(parsed[MON]) == {"open", "high", "low", "close"}


def test_total_return_rows_give_gross_and_net_values() -> None:
    parsed = parse_series(Series.TOTAL_RETURN, body(total_return_row(MON)))
    assert set(parsed[MON]) == {"total_return", "net_total_return"}


def test_the_older_wrapped_answer_is_read_too() -> None:
    wrapped = json.dumps({"d": json.dumps([price_row(MON)])}).encode()
    assert parse_series(Series.PRICE, wrapped) == parse_series(Series.PRICE, body(price_row(MON)))


@pytest.mark.parametrize(
    ("data", "hint"),
    [
        (b"not json", "not JSON"),
        (b'{"error": 1}', "not a list"),
        (body({"Other": "1"}), "HistoricalDate"),
        (body({**price_row(MON), "CLOSE": "-"}), "CLOSE"),
        (body({**price_row(MON), "CLOSE": "0"}), "CLOSE"),
        (body({**price_row(MON), "HistoricalDate": "2015-03-09"}), "2015-03-09"),
        (body({**price_row(MON), "INDEX_NAME": "Nifty Bank"}), "Nifty Bank"),
        (body(price_row(MON), price_row(MON)), "twice"),
    ],
)
def test_an_answer_we_do_not_recognise_is_refused(data: bytes, hint: str) -> None:
    with pytest.raises(AppError) as caught:
        parse_series(Series.PRICE, data)
    assert caught.value.code is ErrorCode.NSE_FORMAT_UNKNOWN
    assert hint in caught.value.detail


def test_the_request_names_the_index_and_the_dates_as_the_site_expects() -> None:
    sent: list[tuple[str, object]] = []

    def post(url: str, payload: object, headers: object) -> bytes:
        sent.append((url, payload))
        return b"[]"

    index_fetch(post)(Series.TOTAL_RETURN, MON, TUE)
    url, payload = sent[0]
    assert url == "https://www.niftyindices.com/BackPage/getTotalReturnIndexString"
    assert payload == {
        "cinfo": "{'name':'NIFTY 50','startDate':'09-Mar-2015','endDate':'10-Mar-2015','indexName':'NIFTY 50'}"
    }
