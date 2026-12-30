"""The check after every rebuild: price jumps that no known corporate action explains."""

import io
from datetime import date, timedelta
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from quant.lake.constants import EXIT_FAILED, EXIT_OK
from quant.lake.nse import backfill
from quant.lake.nse.action_table import ACTION_SCHEMA
from quant.lake.nse.constants import ACTIONS_KEY, CLEAN_PRICES_KEY_TEMPLATE, JUMPS_KEY
from quant.lake.nse.instrument_table import HISTORY_KEY, HISTORY_SCHEMA
from quant.lake.nse.jumps import record_jumps
from quant.lake.nse.parse import PRICE_SCHEMA
from quant.lake.storage import R2Storage

LAST_YEAR, FIRST, SECOND = date(2014, 12, 31), date(2015, 1, 1), date(2015, 1, 2)
RUN = "20261211T120000Z-aaaaaaaa"


def put(storage: R2Storage, key: str, rows: list[dict[str, Any]], schema: pa.Schema) -> None:
    buffer = io.BytesIO()
    pq.write_table(pa.Table.from_pylist(rows, schema=schema), buffer)
    storage.put_bytes(key, buffer.getvalue())


def prices(storage: R2Storage, year: int, closes: dict[date, float]) -> None:
    rows = [
        dict(date=day, symbol="ALPHA", series="EQ", open=p, high=p, low=p, close=p, last=p, prev_close=p, volume=9)
        for day, p in closes.items()
    ]
    put(storage, CLEAN_PRICES_KEY_TEMPLATE.format(year=year), rows, PRICE_SCHEMA)


def bonus(storage: R2Storage, *days: date) -> None:
    rows = [dict(instrument_id="IN-A", symbol="ALPHA", ex_date=day, kind="bonus", new=1, held=1) for day in days]
    put(storage, ACTIONS_KEY, rows, ACTION_SCHEMA)


@pytest.fixture
def lake(storage: R2Storage) -> R2Storage:
    prices(storage, 2014, {LAST_YEAR - timedelta(days=1): 800, LAST_YEAR: 200})
    prices(storage, 2015, {FIRST: 100, SECOND: 50})
    history = dict(instrument_id="IN-A", symbol="ALPHA", isin=None, valid_from=LAST_YEAR - timedelta(days=9))
    put(storage, HISTORY_KEY, [history | dict(valid_to=SECOND, series=None)], HISTORY_SCHEMA)
    bonus(storage)
    return storage


def recorded(storage: R2Storage) -> list[date]:
    return [row["day"] for row in pq.read_table(io.BytesIO(storage.get_bytes(JUMPS_KEY))).to_pylist()]


def test_every_jump_since_2010_is_recorded_new_year_s_day_included(lake: R2Storage) -> None:
    prices(lake, 2009, {date(2009, 12, 30): 9000, date(2009, 12, 31): 1000})
    assert record_jumps(lake, run_id=RUN) == 3
    assert recorded(lake) == [LAST_YEAR, FIRST, SECOND]


def test_a_jump_explained_since_goes_whatever_its_year(lake: R2Storage) -> None:
    record_jumps(lake, run_id=RUN)
    bonus(lake, FIRST)
    record_jumps(lake, run_id=RUN)
    assert recorded(lake) == [LAST_YEAR, SECOND]


def test_a_recent_jump_is_a_warning_that_says_what_to_do(lake: R2Storage, capsys: pytest.CaptureFixture[str]) -> None:
    record_jumps(lake, run_id=RUN)
    out = capsys.readouterr().out
    assert out.count("lake.nse.jumps.unexplained") == 3
    assert "ALPHA opened at 0.50 times its last close on 2015-01-02" in out
    assert "action_fixes.toml" in out


def test_an_old_jump_is_recorded_without_a_warning(lake: R2Storage, capsys: pytest.CaptureFixture[str]) -> None:
    later = {SECOND + timedelta(days=n): 50.0 for n in range(1, 30)}
    prices(lake, 2015, {FIRST: 100, SECOND: 50, **later})
    history = pq.read_table(io.BytesIO(lake.get_bytes(HISTORY_KEY))).to_pylist()
    put(lake, HISTORY_KEY, [history[0] | dict(valid_to=max(later))], HISTORY_SCHEMA)
    record_jumps(lake, run_id=RUN)
    assert len(recorded(lake)) == 3
    assert "lake.nse.jumps.unexplained" not in capsys.readouterr().out


def test_before_there_are_actions_there_is_nothing_to_check(lake: R2Storage) -> None:
    lake.delete(ACTIONS_KEY)
    assert backfill.check_jumps(lake, run_id=RUN) == EXIT_OK
    assert JUMPS_KEY not in {key for key, _ in lake.list_objects()}


def test_the_step_fails_the_run_only_when_it_cannot_check(lake: R2Storage) -> None:
    assert backfill.check_jumps(lake, run_id=RUN) == EXIT_OK
    lake.delete(HISTORY_KEY)
    assert backfill.check_jumps(lake, run_id=RUN) == EXIT_FAILED
