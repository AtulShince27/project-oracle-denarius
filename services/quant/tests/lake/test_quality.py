import pyarrow as pa
import pyarrow.compute as pc

from quant.lake.quality import Check, apply_checks


def positive_close(table: pa.Table) -> pa.ChunkedArray:
    return pc.less_equal(table["close"], 0)


def no_null_symbol(table: pa.Table) -> pa.ChunkedArray:
    return pc.is_null(table["symbol"])


CHECKS = [Check("close_positive", positive_close), Check("symbol_present", no_null_symbol)]


def test_rows_failing_any_check_are_split_off_with_the_reasons() -> None:
    table = pa.table({"symbol": ["A", None, "C"], "close": [10.0, 5.0, -1.0]})
    result = apply_checks(table, CHECKS)
    assert result.passed.column("symbol").to_pylist() == ["A"]
    assert result.failed.num_rows == 2
    assert result.failed_by_check == {"close_positive": 1, "symbol_present": 1}


def test_a_clean_table_passes_whole() -> None:
    table = pa.table({"symbol": ["A"], "close": [1.0]})
    result = apply_checks(table, CHECKS)
    assert result.passed.num_rows == 1
    assert result.failed.num_rows == 0
    assert result.failed_by_check == {"close_positive": 0, "symbol_present": 0}
