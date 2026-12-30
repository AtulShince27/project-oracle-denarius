"""The Nifty 50 benchmark: price and total return from 2006, checked against our calendar."""

import io
from collections.abc import Callable
from datetime import UTC, date, datetime

import pyarrow.parquet as pq
import pytest

from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake.calendars import sessions_between
from quant.lake.constants import SIZE_STOP_BYTES, Market
from quant.lake.nse.benchmark import BENCHMARK_KEY, update_benchmark
from quant.lake.nse.index_series import Series
from quant.lake.storage import R2Storage
from tests.lake.nse.index_site import IndexSite, Row, level, price_row

NOW = datetime(2015, 3, 12, 15, tzinfo=UTC)
MON, TUE, WED, THU = date(2015, 3, 9), date(2015, 3, 10), date(2015, 3, 11), date(2015, 3, 12)
MUHURAT_2014 = date(2014, 10, 23)


def run(storage: R2Storage, site: IndexSite, latest: date, run_id: str = "20150312T150000Z-a") -> None:
    update_benchmark(storage, site, latest, run_id=run_id, now=NOW)


def rows(storage: R2Storage) -> dict[date, dict[str, object]]:
    table = pq.read_table(io.BytesIO(storage.get_bytes(BENCHMARK_KEY)))
    return {row["date"]: row for row in table.to_pylist()}


def test_the_first_run_takes_the_whole_history_from_2006(storage: R2Storage) -> None:
    site = IndexSite()
    run(storage, site, TUE)
    assert site.asked == [(Series.PRICE, date(2006, 1, 1), TUE), (Series.TOTAL_RETURN, date(2006, 1, 1), TUE)]
    stored = rows(storage)
    assert (min(stored), max(stored)) == (date(2006, 1, 2), TUE)
    assert stored[MON]["close"] == level(MON)
    assert stored[MON]["high"] == level(MON) + 2
    assert float(str(stored[MON]["total_return"])) > level(MON)
    assert stored[MON]["ingested_at"] == NOW
    assert stored[MON]["source"] == "nse_indices"


def test_muhurat_days_are_left_out_like_in_the_prices(storage: R2Storage) -> None:
    run(storage, IndexSite(), TUE)
    assert MUHURAT_2014 not in rows(storage)


def test_later_runs_ask_only_for_the_last_days_and_keep_the_rest(storage: R2Storage) -> None:
    run(storage, IndexSite(), TUE)
    before = rows(storage)
    site = IndexSite()
    run(storage, site, WED, "20150311T150000Z-b")
    first_asked = site.asked[0][1]
    assert date(2015, 2, 15) < first_asked < TUE  # a short overlap, not the history again
    after = rows(storage)
    assert set(after) - set(before) == {WED}
    assert after[MON] == before[MON]


def test_a_benchmark_already_current_asks_for_nothing(storage: R2Storage) -> None:
    run(storage, IndexSite(), TUE)
    site = IndexSite()
    run(storage, site, TUE, "20150310T170000Z-b")
    run(storage, site, MON, "20150310T180000Z-c")  # a backfill of an older year
    assert site.asked == []


def test_each_answer_is_kept_as_downloaded_and_the_old_table_is_snapshotted(storage: R2Storage) -> None:
    run(storage, IndexSite(), TUE)
    run(storage, IndexSite(), WED, "20150311T150000Z-b")
    raw = [key for key, _ in storage.list_objects("raw/nse/index/nifty50/")]
    assert len(raw) == 4
    assert "raw/nse/index/nifty50/price/2015/2006-01-01_2015-03-10_20150312T150000Z-a.json" in raw
    assert [k for k, _ in storage.list_objects("snapshots/20150311T150000Z-b/")] == [
        f"snapshots/20150311T150000Z-b/{BENCHMARK_KEY}"
    ]
    assert any("nse_benchmark" in key for key, _ in storage.list_objects("runs/"))


@pytest.mark.parametrize("late", [{Series.PRICE, Series.TOTAL_RETURN}, {Series.TOTAL_RETURN}, {Series.PRICE}])
def test_a_latest_session_not_posted_yet_is_a_warning_and_the_next_run_adds_it(
    storage: R2Storage, capsys: pytest.CaptureFixture[str], late: set[Series]
) -> None:
    run(storage, IndexSite(), TUE)
    run(storage, IndexSite(drop={series: {WED} for series in late}), WED, "20150311T150000Z-b")
    assert max(rows(storage)) == TUE
    assert "lake.nse.benchmark.not_published" in capsys.readouterr().out
    run(storage, IndexSite(), WED, "20150311T170000Z-c")
    assert max(rows(storage)) == WED


def failing(storage: R2Storage, site: IndexSite, latest: date) -> AppError:
    with pytest.raises(AppError) as caught:
        run(storage, site, latest, "20150312T170000Z-bad")
    return caught.value


def test_an_older_missing_session_fails_and_changes_nothing(storage: R2Storage) -> None:
    run(storage, IndexSite(), MON)
    err = failing(storage, IndexSite(drop={Series.PRICE: {TUE}, Series.TOTAL_RETURN: {TUE}}), WED)
    assert err.code is ErrorCode.BENCHMARK_CHECK_FAILED
    assert "2015-03-10" in err.detail
    assert max(rows(storage)) == MON


def test_an_index_day_our_calendar_does_not_have_fails(storage: R2Storage) -> None:
    saturday = date(2015, 3, 7)

    def add(found: list[Row]) -> list[Row]:
        return [*found, price_row(saturday)]

    err = failing(storage, IndexSite(edit={Series.PRICE: add}), TUE)
    assert err.code is ErrorCode.BENCHMARK_CHECK_FAILED
    assert "2015-03-07" in err.detail and "calendar" in err.detail


def revise(day: date, **values: str) -> Callable[[list[Row]], list[Row]]:
    """An edit that changes some of one day's fields, in either series."""
    text = f"{day:%d %b %Y}"
    return lambda found: [{**r, **values} if text in (r.get("HistoricalDate"), r.get("Date")) else r for r in found]


def test_an_older_stored_value_nse_has_changed_is_reported_not_overwritten(storage: R2Storage) -> None:
    run(storage, IndexSite(), TUE)
    err = failing(storage, IndexSite(edit={Series.PRICE: revise(MON, CLOSE=f"{level(MON) + 1:.2f}")}), WED)
    assert err.code is ErrorCode.BENCHMARK_CHECK_FAILED
    assert "2015-03-09" in err.detail
    assert rows(storage)[MON]["close"] == level(MON)
    assert max(rows(storage)) == TUE


def test_the_newest_stored_day_may_be_corrected_by_nse_with_a_warning(
    storage: R2Storage, capsys: pytest.CaptureFixture[str]
) -> None:
    early = f"{level(TUE) + 1:.2f}"  # posted first, corrected later the same evening
    run(storage, IndexSite(edit={Series.PRICE: revise(TUE, CLOSE=early)}), TUE)
    assert rows(storage)[TUE]["close"] == float(early)
    run(storage, IndexSite(), WED, "20150311T150000Z-b")
    assert rows(storage)[TUE]["close"] == level(TUE)
    out = capsys.readouterr().out
    assert "lake.nse.benchmark.corrected" in out
    assert "2015-03-10" in out


@pytest.mark.parametrize(
    "bad",
    [{"CLOSE": "1.00"}, {"HIGH": "1.00"}, {"LOW": "99999.00"}, {"OPEN": "99999.00"}],
)
def test_a_day_whose_high_and_low_do_not_hold_its_open_and_close_is_not_stored(
    storage: R2Storage, bad: dict[str, str]
) -> None:
    run(storage, IndexSite(), TUE)
    err = failing(storage, IndexSite(edit={Series.PRICE: revise(WED, **bad)}), WED)
    assert err.code is ErrorCode.BENCHMARK_CHECK_FAILED
    assert "2015-03-11" in err.detail
    assert max(rows(storage)) == TUE


def test_a_total_return_that_leaps_ahead_of_the_price_fails(storage: R2Storage) -> None:
    run(storage, IndexSite(), TUE)
    site = IndexSite(edit={Series.TOTAL_RETURN: revise(WED, TotalReturnsIndex="99999")})
    err = failing(storage, site, WED)
    assert "total return" in err.detail
    assert max(rows(storage)) == TUE


def test_a_full_bucket_stops_before_anything_is_asked_for(storage: R2Storage) -> None:
    site = IndexSite()
    with pytest.raises(AppError) as caught:
        update_benchmark(storage, site, TUE, run_id="r", now=NOW, measure=lambda: SIZE_STOP_BYTES)
    assert caught.value.code is ErrorCode.LAKE_STORAGE_FULL
    assert site.asked == []


def test_a_long_outage_is_filled_in_one_run(storage: R2Storage) -> None:
    run(storage, IndexSite(), date(2015, 1, 20))
    run(storage, IndexSite(), WED, "20150311T150000Z-b")
    assert set(sessions_between(Market.INDIA, date(2015, 1, 1), WED)) <= set(rows(storage))


def test_a_first_run_without_the_latest_session_stores_the_rest(storage: R2Storage) -> None:
    run(storage, IndexSite(drop={Series.PRICE: {TUE}}), TUE)
    assert max(rows(storage)) == MON


def test_a_total_return_that_falls_behind_the_price_fails(storage: R2Storage) -> None:
    run(storage, IndexSite(), TUE)

    def sink(found: list[Row]) -> list[Row]:
        return [{**r, "TotalReturnsIndex": "1.00"} if r["Date"] == "11 Mar 2015" else r for r in found]

    err = failing(storage, IndexSite(edit={Series.TOTAL_RETURN: sink}), WED)
    assert err.code is ErrorCode.BENCHMARK_CHECK_FAILED
    assert "total return" in err.detail


def test_the_run_logs_the_days_added(storage: R2Storage, capsys: pytest.CaptureFixture[str]) -> None:
    run(storage, IndexSite(), TUE)
    capsys.readouterr()
    run(storage, IndexSite(), THU, "20150312T150000Z-b")
    out = capsys.readouterr().out
    assert "lake.nse.benchmark.succeeded" in out
    assert "2 sessions added" in out
