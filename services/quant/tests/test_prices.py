"""GET /prices/{symbol}: one share's adjusted history from the local copy of the lake."""

from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from quant.app import create_app
from quant.config import Settings
from quant.lake import price_history
from quant.lake.local_copy import Copy
from tests.lake.research_lake import D, Lake

NOW = datetime(2015, 3, 10, 19, 0, tzinfo=UTC)  # 00:30 on Wednesday 11 March in India: Tuesday's session is due


class Held:
    """A LakeCopy that holds this copy and has nothing to fetch."""

    def __init__(self, current: Copy | None) -> None:
        self.current = current


def serve(copy: Copy | None) -> TestClient:
    app = create_app(Settings(env="test", log_json=True))
    app.state.lake_copy = Held(copy)
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def lake(tmp_path: Path) -> Lake:
    lake = Lake(tmp_path)
    lake.company("IN-A", "ABC", [100, 102, 51, 52, 53, 54])
    lake.action("split", D[2], face_before=10.0, face_after=5.0)
    return lake


@pytest.fixture(autouse=True)
def clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(price_history, "now", lambda: NOW)


def client_for(lake: Lake, through: date = D[-1]) -> TestClient:
    lake.save()
    return serve(Copy(lake.root, through, {}))


def bars(body: dict[str, Any], name: str) -> list[float]:
    return [bar[name] for bar in body["bars"]]


def test_a_split_does_not_show_as_a_fall(lake: Lake) -> None:
    res = client_for(lake).get("/prices/ABC")
    assert res.status_code == 200
    body = res.json()
    assert body["symbol"] == "ABC"
    assert body["instrumentId"] == "IN-A"
    assert [bar["date"] for bar in body["bars"]] == [day.isoformat() for day in D]
    assert bars(body, "close") == pytest.approx([50, 51, 51, 52, 53, 54])
    assert bars(body, "open") == pytest.approx([50, 51, 51, 52, 53, 54])
    assert bars(body, "volume") == pytest.approx([200, 200, 100, 100, 100, 100])


def test_dividends_are_in_the_total_return_and_not_in_the_price(tmp_path: Path) -> None:
    lake = Lake(tmp_path)
    lake.company("IN-A", "ABC", [100, 100, 90, 90, 90, 90])
    lake.action("dividend", D[2], cash=10.0)
    body = client_for(lake).get("/prices/ABC").json()
    assert bars(body, "close") == pytest.approx([100, 100, 90, 90, 90, 90])
    assert bars(body, "totalReturnClose") == pytest.approx([90] * 6)


def test_it_can_start_at_a_date_without_changing_the_prices(lake: Lake) -> None:
    client = client_for(lake)
    part = client.get("/prices/ABC", params={"from": D[1].isoformat()}).json()
    assert part["bars"] == client.get("/prices/ABC").json()["bars"][1:]


def test_an_old_ticker_and_the_new_one_give_the_same_company(tmp_path: Path) -> None:
    lake = Lake(tmp_path)
    lake.listed("IN-A", "OLD", D[0], D[2])
    lake.listed("IN-A", "NEW", D[3], D[5])
    for day in D[:3]:
        lake.trade("OLD", day, 10)
    for day in D[3:]:
        lake.trade("NEW", day, 11)
    client = client_for(lake)
    old, new = client.get("/prices/OLD").json(), client.get("/prices/NEW").json()
    assert len(new["bars"]) == 6
    assert old == new
    assert old["symbol"] == "NEW"  # the name it trades under now


def test_a_ticker_used_by_two_companies_gives_the_one_that_has_it_now(tmp_path: Path) -> None:
    lake = Lake(tmp_path)
    lake.listed("IN-GONE", "ABC", D[0], D[1])
    lake.listed("IN-NOW", "ABC", D[3], D[5])
    for day, close in ((D[0], 1), (D[1], 1), (D[3], 50), (D[4], 50), (D[5], 50)):
        lake.trade("ABC", day, close)
    body = client_for(lake).get("/prices/ABC").json()
    assert body["instrumentId"] == "IN-NOW"
    assert bars(body, "close") == [50, 50, 50]


def test_prices_from_before_a_capital_reduction_are_left_out(tmp_path: Path) -> None:
    """The old shares have no fixed worth in new ones, so an indicator must not look across it."""
    lake = Lake(tmp_path)
    lake.company("IN-A", "ABC", [1, 1, 1, 100, 101, 102])
    lake.action("capital_reduction", D[3])
    body = client_for(lake).get("/prices/ABC").json()
    assert bars(body, "close") == [100, 101, 102]


@pytest.mark.parametrize(
    ("through", "missed", "freshness"),
    [(D[5], 0, "fresh"), (D[4], 1, "behind"), (D[3], 2, "behind"), (D[2], 3, "stale")],
)
def test_it_says_how_fresh_the_lake_is(lake: Lake, through: date, missed: int, freshness: str) -> None:
    body = client_for(lake, through).get("/prices/ABC").json()
    assert body["asOf"] == through.isoformat()
    assert body["missedSessions"] == missed
    assert body["freshness"] == freshness


def test_todays_session_is_not_missed_until_the_nightly_job_has_had_its_time(
    lake: Lake, monkeypatch: pytest.MonkeyPatch
) -> None:
    evening = datetime(2015, 3, 10, 14, 0, tzinfo=UTC)  # 19:30 in India: the market is shut, the job has not run
    monkeypatch.setattr(price_history, "now", lambda: evening)
    assert client_for(lake, D[4]).get("/prices/ABC").json()["freshness"] == "fresh"


def test_an_unknown_ticker_is_a_404(lake: Lake) -> None:
    res = client_for(lake).get("/prices/NOPE")
    assert res.status_code == 404
    assert res.json()["code"] == "SYMBOL_NOT_IN_LAKE"
    assert "NOPE" in res.json()["detail"]


@pytest.mark.parametrize("ready", [False, True])
def test_without_a_copy_it_says_the_lake_is_not_ready(ready: bool) -> None:
    client = serve(None)
    if not ready:
        client.app.state.lake_copy = None  # type: ignore[attr-defined]  # no R2 keys: the service has no copy at all
    res = client.get("/prices/ABC")
    assert res.status_code == 503
    assert res.json()["code"] == "LAKE_COPY_NOT_READY"


@pytest.mark.parametrize("symbol", ["abc", "ABC'--", "A" * 40, "RELIANCE.NS"])
def test_a_symbol_that_cannot_be_an_nse_ticker_is_refused(lake: Lake, symbol: str) -> None:
    res = client_for(lake).get(f"/prices/{symbol}")
    assert res.status_code == 400
    assert res.json()["code"] == "VALIDATION_FAILED"


def test_tickers_with_an_ampersand_or_a_dash_work(tmp_path: Path) -> None:
    lake = Lake(tmp_path)
    lake.company("IN-A", "M&M", [10] * 6)
    lake.company("IN-B", "BAJAJ-AUTO", [20] * 6)
    client = client_for(lake)
    assert client.get("/prices/M%26M").json()["instrumentId"] == "IN-A"
    assert client.get("/prices/BAJAJ-AUTO").json()["instrumentId"] == "IN-B"


def test_the_read_is_logged_with_its_symbol_rows_and_time(lake: Lake, capsys: pytest.CaptureFixture[str]) -> None:
    client_for(lake).get("/prices/ABC", headers={"x-request-id": "from-the-api"})
    line = next(line for line in capsys.readouterr().out.splitlines() if "prices.history.succeeded" in line)
    for part in ('"symbol": "ABC"', '"rows": 6', '"durationMs"', '"reqId": "from-the-api"', '"source": "lake"'):
        assert part in line
