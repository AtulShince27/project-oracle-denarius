import io
from datetime import UTC, date, datetime

import pyarrow.parquet as pq
import pytest

from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake.constants import SIZE_STOP_BYTES, SNAPSHOTS_KEPT
from quant.lake.nse.clean import Outcome, YearResult, clean_key, rebuild_year
from quant.lake.nse.urls import bhavcopy_file
from quant.lake.storage import R2Storage
from tests.lake.nse.fixtures import CM_HEADER, zipped

MON, TUE, WED = date(2015, 3, 9), date(2015, 3, 10), date(2015, 3, 11)
NOW = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)


def day_zip(day: date, *rows: str) -> bytes:
    stamp = f"{day:%d}-MAR-{day:%Y}"
    lines = rows or ("ALPHATEST,EQ,100,110,95,105,105,100,1000,105000,{d},10,INE000Z01011,",)
    return zipped(CM_HEADER, *(line.format(d=stamp) for line in lines))


class Fetch:
    def __init__(self, files: dict[date, bytes]) -> None:
        self.files = {bhavcopy_file(d).url: data for d, data in files.items()}
        self.asked: list[str] = []

    def __call__(self, url: str) -> bytes:
        self.asked.append(url)
        if url not in self.files:
            raise AppError(ErrorCode.NSE_FILE_MISSING, f"no file at {url}")
        return self.files[url]


def rebuild(storage: R2Storage, fetch: Fetch, days: list[date], run: str = "20261211T120000Z-a") -> YearResult:
    return rebuild_year(storage, fetch, 2015, days, run_id=run, now=NOW)


def read_clean(storage: R2Storage) -> list[dict[str, object]]:
    return pq.read_table(io.BytesIO(storage.get_bytes(clean_key(2015)))).to_pylist()


def test_a_year_downloads_raw_files_and_writes_one_clean_file(storage: R2Storage) -> None:
    result = rebuild(storage, Fetch({MON: day_zip(MON), TUE: day_zip(TUE)}), [MON, TUE])
    assert result.outcome is Outcome.SUCCEEDED
    rows = read_clean(storage)
    assert [(r["date"], r["symbol"]) for r in rows] == [(MON, "ALPHATEST"), (TUE, "ALPHATEST")]
    assert all(r["ingested_at"] == NOW for r in rows)
    assert storage.get_bytes(bhavcopy_file(MON).raw_key) == day_zip(MON)


def test_raw_files_already_in_the_lake_are_not_downloaded_again(storage: R2Storage) -> None:
    rebuild(storage, Fetch({MON: day_zip(MON)}), [MON])
    again = Fetch({})
    assert rebuild(storage, again, [MON], run="20261212T120000Z-b").outcome is Outcome.SUCCEEDED
    assert again.asked == []


def test_a_day_nse_has_no_file_for_fails_the_run_but_the_rest_is_written(storage: R2Storage) -> None:
    result = rebuild(storage, Fetch({MON: day_zip(MON)}), [MON, TUE])
    assert result.outcome is Outcome.FAILED
    assert result.days_missing == [TUE]
    assert len(read_clean(storage)) == 1


def test_failing_rows_are_quarantined_and_kept_out_of_clean(storage: R2Storage) -> None:
    bad = "BADTEST,EQ,100,110,95,0,105,100,1000,105000,{d},10,INE000Z09999,"
    good = "ALPHATEST,EQ,100,110,95,105,105,100,1000,105000,{d},10,INE000Z01011,"
    result = rebuild(storage, Fetch({MON: day_zip(MON, good, bad)}), [MON])
    assert result.outcome is Outcome.FAILED
    assert result.quarantined == 1
    assert [r["symbol"] for r in read_clean(storage)] == ["ALPHATEST"]
    keys = [key for key, _ in storage.list_objects("quarantine/")]
    assert len(keys) == 1
    assert pq.read_table(io.BytesIO(storage.get_bytes(keys[0]))).column("symbol").to_pylist() == ["BADTEST"]


def test_big_moves_are_counted_for_review_without_failing(storage: R2Storage) -> None:
    jump = "JUMPTEST,EQ,100,140,95,135,135,100,1000,135000,{d},10,INE000Z02019,"
    result = rebuild(storage, Fetch({MON: day_zip(MON, jump)}), [MON])
    assert result.outcome is Outcome.SUCCEEDED
    assert result.big_moves == 1


def test_the_previous_clean_file_is_snapshotted_and_only_the_last_runs_are_kept(storage: R2Storage) -> None:
    fetch = Fetch({MON: day_zip(MON)})
    runs = [f"20261211T12000{i}Z-r{i}" for i in range(SNAPSHOTS_KEPT + 2)]
    for run in runs:
        rebuild(storage, fetch, [MON], run=run)
    snapshot_runs = sorted({key.split("/")[1] for key, _ in storage.list_objects("snapshots/")})
    assert snapshot_runs == runs[-SNAPSHOTS_KEPT:]


def test_the_run_is_logged_with_its_outcome(storage: R2Storage) -> None:
    rebuild(storage, Fetch({MON: day_zip(MON)}), [MON])
    keys = [key for key, _ in storage.list_objects("runs/")]
    assert len(keys) == 1
    record = pq.read_table(io.BytesIO(storage.get_bytes(keys[0]))).to_pylist()[0]
    assert (record["dataset"], record["rows_out"], record["outcome"]) == ("nse_prices_2015", 1, "succeeded")


def test_nothing_is_written_when_the_bucket_is_at_the_stop_limit(storage: R2Storage) -> None:
    with pytest.raises(AppError) as info:
        rebuild_year(
            storage, Fetch({MON: day_zip(MON)}), 2015, [MON], run_id="x", now=NOW, measure=lambda: SIZE_STOP_BYTES
        )
    assert info.value.code is ErrorCode.LAKE_STORAGE_FULL
    assert list(storage.list_objects()) == []


def test_a_year_with_no_readable_day_writes_no_clean_file(storage: R2Storage) -> None:
    result = rebuild(storage, Fetch({}), [MON, WED])
    assert result.outcome is Outcome.FAILED
    assert [key for key, _ in storage.list_objects("clean/")] == []


class Refusing(R2Storage):
    """The lake refuses reads, as with a wrong key: never mistake that for NSE having no file."""

    def __init__(self, inner: R2Storage, code: ErrorCode) -> None:
        self.__dict__.update(inner.__dict__)
        self.code = code

    def get_bytes(self, key: str) -> bytes:
        raise AppError(self.code)


@pytest.mark.parametrize("code", [ErrorCode.LAKE_ACCESS_DENIED, ErrorCode.LAKE_UNAVAILABLE])
def test_a_lake_that_refuses_reads_stops_the_rebuild_instead_of_marking_days_missing(
    storage: R2Storage, code: ErrorCode
) -> None:
    with pytest.raises(AppError) as info:
        rebuild_year(Refusing(storage, code), Fetch({MON: day_zip(MON)}), 2015, [MON], run_id="x", now=NOW)
    assert info.value.code is code


def test_a_rebuild_from_the_same_raw_files_keeps_the_same_rows_and_only_restamps_them(storage: R2Storage) -> None:
    fetch = Fetch({MON: day_zip(MON), TUE: day_zip(TUE)})
    rebuild(storage, fetch, [MON, TUE])
    first = read_clean(storage)
    rebuild_year(storage, fetch, 2015, [MON, TUE], run_id="20261212T120000Z-b", now=datetime(2026, 12, 12, tzinfo=UTC))
    second = read_clean(storage)
    without_stamp = [{k: v for k, v in r.items() if k != "ingested_at"} for r in first]
    assert [{k: v for k, v in r.items() if k != "ingested_at"} for r in second] == without_stamp
    assert {r["ingested_at"] for r in second} == {datetime(2026, 12, 12, tzinfo=UTC)}


def test_a_year_with_no_sessions_says_so_and_writes_nothing(
    storage: R2Storage, capsys: pytest.CaptureFixture[str]
) -> None:
    result = rebuild(storage, Fetch({}), [])
    assert result.outcome is Outcome.FAILED
    assert "no NSE sessions" in capsys.readouterr().out
    assert list(storage.list_objects()) == []


class QuarantineFails(R2Storage):
    """The quarantine write fails: the clean file must not have been replaced yet."""

    def __init__(self, inner: R2Storage) -> None:
        self.__dict__.update(inner.__dict__)

    def put_bytes(self, key: str, data: bytes, *, overwrite: bool = True) -> None:
        if key.startswith("quarantine/"):
            raise AppError(ErrorCode.LAKE_UNAVAILABLE)
        super().put_bytes(key, data, overwrite=overwrite)


def test_quarantine_is_written_before_the_clean_file_is_replaced(storage: R2Storage) -> None:
    bad = "BADTEST,EQ,100,110,95,0,105,100,1000,105000,{d},10,INE000Z09999,"
    with pytest.raises(AppError) as info:
        rebuild(QuarantineFails(storage), Fetch({MON: day_zip(MON, bad)}), [MON])
    assert "20261211T120000Z-a" in info.value.detail
    assert [key for key, _ in storage.list_objects("clean/")] == []


def _day_with(bad: int, total: int) -> bytes:
    good = "GOOD{i}TEST,EQ,100,110,95,105,105,100,1000,105000,{{d}},10,,"
    zero_close = "BAD{i}TEST,EQ,100,110,95,0,105,100,1000,105000,{{d}},10,,"
    rows = [zero_close.format(i=i) for i in range(bad)] + [good.format(i=i) for i in range(total - bad)]
    return day_zip(MON, *rows)


def test_a_few_quarantined_rows_within_the_limit_do_not_fail_the_year(
    storage: R2Storage, capsys: pytest.CaptureFixture[str]
) -> None:
    result = rebuild(storage, Fetch({MON: _day_with(1, 200)}), [MON])  # 0.5%: at the limit, not over it
    assert result.outcome is Outcome.SUCCEEDED
    assert result.quarantined == 1
    # a zero close also puts the low above the close: one row can fail several checks
    assert result.failed_by_check == {"close_missing_or_not_positive": 1, "low_high_out_of_order": 1}
    out = capsys.readouterr().out
    assert "[warning" in out
    checks = "close_missing_or_not_positive 1, low_high_out_of_order 1"
    assert f"1 quarantined (0.50% of 200, limit 0.50%; by check: {checks})" in out


def test_quarantined_rows_over_the_limit_fail_the_year(storage: R2Storage) -> None:
    result = rebuild(storage, Fetch({MON: _day_with(2, 200)}), [MON])  # 1.0%
    assert result.outcome is Outcome.FAILED
    assert result.quarantined == 2


def test_a_clean_year_logs_at_info(storage: R2Storage, capsys: pytest.CaptureFixture[str]) -> None:
    rebuild(storage, Fetch({MON: _day_with(0, 3)}), [MON])
    finished = [line for line in capsys.readouterr().out.splitlines() if "year_finished" in line]
    assert finished
    assert "[info" in finished[0]
    assert "0 quarantined," in finished[0]
