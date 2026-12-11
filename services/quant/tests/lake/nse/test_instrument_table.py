import io
from datetime import UTC, date, datetime

import pyarrow.parquet as pq
import pytest

from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake.nse.clean import Outcome, rebuild_year
from quant.lake.nse.constants import SYMBOL_CHANGES_URL
from quant.lake.nse.instrument_table import HISTORY_KEY, INSTRUMENTS_KEY, REVIEWS_KEY, TableResult, build_instruments
from quant.lake.nse.overrides import parse_overrides
from quant.lake.storage import R2Storage
from tests.lake.nse.test_clean import Fetch, day_zip

MON, TUE = date(2015, 3, 9), date(2015, 3, 10)
NOW = datetime(2026, 12, 12, 1, 0, tzinfo=UTC)
CHANGES = b"NAME OF THE COMPANY,OLD SYMBOL,NEW SYMBOL,EFFECTIVE DATE\nAlpha,OLDTEST,NEWTEST,10-MAR-2015\n"
ROW = "{s},EQ,100,110,95,105,105,100,1000,105000,{{d}},10,,"


class WithChanges(Fetch):
    def __init__(self, changes: bytes | None = CHANGES) -> None:
        super().__init__({})
        if changes is not None:
            self.files[SYMBOL_CHANGES_URL] = changes


def seed(storage: R2Storage) -> None:
    """Two clean days: OLDTEST becomes NEWTEST on Tuesday; STEADY trades both days."""
    days = {MON: day_zip(MON, ROW.format(s="OLDTEST"), ROW.format(s="STEADY"))}
    days[TUE] = day_zip(TUE, ROW.format(s="NEWTEST"), ROW.format(s="STEADY")).replace(b"09-MAR", b"10-MAR")
    rebuild_year(storage, Fetch(days), 2015, [MON, TUE], run_id="20261211T000000Z-seed", now=NOW)


def table(storage: R2Storage, key: str) -> list[dict[str, object]]:
    return pq.read_table(io.BytesIO(storage.get_bytes(key))).to_pylist()


def build(storage: R2Storage, fetch: Fetch, overrides: str = "") -> TableResult:
    return build_instruments(storage, fetch, run_id="20261212T010000Z-t", now=NOW, overrides=parse_overrides(overrides))


def test_builds_history_instruments_and_reviews_from_every_clean_year(storage: R2Storage) -> None:
    seed(storage)
    result = build(storage, WithChanges())
    assert result.outcome is Outcome.SUCCEEDED
    ids = {row["instrument_id"] for row in table(storage, INSTRUMENTS_KEY)}
    assert ids == {"IN-OLDTEST-20150309", "IN-STEADY-20150309"}
    renamed = [row for row in table(storage, HISTORY_KEY) if row["instrument_id"] == "IN-OLDTEST-20150309"]
    assert [row["symbol"] for row in renamed] == ["OLDTEST", "NEWTEST"]
    assert table(storage, REVIEWS_KEY) == []


def test_the_symbol_change_list_is_kept_in_raw_and_used_when_nse_is_unreachable(storage: R2Storage) -> None:
    seed(storage)
    build(storage, WithChanges())
    stored = [key for key, _ in storage.list_objects("raw/nse/reference/symbolchange/")]
    assert stored == ["raw/nse/reference/symbolchange/2026-12-12.csv"]
    later = build_instruments(
        storage, WithChanges(None), run_id="20261213T010000Z-u", now=datetime(2026, 12, 13, tzinfo=UTC), overrides=[]
    )
    assert later.outcome is Outcome.SUCCEEDED
    assert len(table(storage, INSTRUMENTS_KEY)) == 2  # the rename still linked, from the stored copy


def test_without_any_symbol_change_list_the_build_fails_and_writes_nothing(storage: R2Storage) -> None:
    seed(storage)
    assert build(storage, WithChanges(None)).outcome is Outcome.FAILED
    assert [key for key, _ in storage.list_objects("clean/instruments/")] == []


def test_without_clean_prices_there_is_nothing_to_build(storage: R2Storage) -> None:
    assert build(storage, WithChanges()).outcome is Outcome.FAILED
    assert [key for key, _ in storage.list_objects("clean/instruments/")] == []


def test_an_override_that_names_no_listing_stops_the_build(storage: R2Storage) -> None:
    seed(storage)
    bad = (
        '[[link]]\nreason = "x"\n'
        'listings = [{ symbol = "GHOST", first = "2015-03-09" }, { symbol = "STEADY", first = "2015-03-09" }]'
    )
    with pytest.raises(AppError) as info:
        build(storage, WithChanges(), bad)
    assert info.value.code is ErrorCode.LAKE_OVERRIDE_INVALID


def test_the_build_is_logged_in_the_run_log(storage: R2Storage) -> None:
    seed(storage)
    build(storage, WithChanges())
    rows = [table(storage, key)[0] for key, _ in storage.list_objects("runs/") if "nse_instruments" in key]
    assert [(r["dataset"], r["rows_out"], r["outcome"]) for r in rows] == [("nse_instruments", 2, "succeeded")]


def test_nothing_is_built_when_the_bucket_is_at_the_stop_limit(storage: R2Storage) -> None:
    from quant.lake.constants import SIZE_STOP_BYTES

    seed(storage)
    with pytest.raises(AppError) as info:
        build_instruments(storage, WithChanges(), run_id="r", now=NOW, overrides=[], measure=lambda: SIZE_STOP_BYTES)
    assert info.value.code is ErrorCode.LAKE_STORAGE_FULL


def test_a_lake_that_refuses_to_store_the_change_list_stops_the_build(storage: R2Storage) -> None:
    from tests.lake.nse.test_clean import Refusing

    seed(storage)

    class NoWrites(Refusing):
        def get_bytes(self, key: str) -> bytes:
            return R2Storage.get_bytes(self, key)

        def put_bytes(self, key: str, data: bytes, *, overwrite: bool = True) -> None:
            raise AppError(ErrorCode.LAKE_ACCESS_DENIED)

    with pytest.raises(AppError) as info:
        build(NoWrites(storage, ErrorCode.LAKE_ACCESS_DENIED), WithChanges())
    assert info.value.code is ErrorCode.LAKE_ACCESS_DENIED
