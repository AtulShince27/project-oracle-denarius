from datetime import UTC, datetime, timedelta

import pytest

from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake.nse.constants import SYMBOL_CHANGES_MAX_AGE_DAYS, SYMBOL_CHANGES_URL
from quant.lake.nse.symbol_changes import RAW_PREFIX, load_symbol_changes
from quant.lake.storage import R2Storage

NOW = datetime(2026, 12, 12, 1, 0, tzinfo=UTC)
RUN = "20261212T010000Z-t"
CHANGES = b"NAME OF THE COMPANY,OLD SYMBOL,NEW SYMBOL,EFFECTIVE DATE\nAlpha,OLDTEST,NEWTEST,10-MAR-2015\n"
NEWER = CHANGES + b"Beta,OLDB,NEWB,11-MAR-2015\n"


def serving(body: bytes) -> object:
    return lambda url: body


def failing(code: ErrorCode) -> object:
    def fetch(url: str) -> bytes:
        raise AppError(code, f"{code.value} at {url}")

    return fetch


def stored(storage: R2Storage) -> list[str]:
    return [key for key, _ in storage.list_objects(RAW_PREFIX)]


def load(storage: R2Storage, fetch: object, now: datetime = NOW, run_id: str = RUN):  # type: ignore[no-untyped-def]
    return load_symbol_changes(storage, fetch, now=now, run_id=run_id)  # type: ignore[arg-type]


def test_todays_list_is_parsed_and_kept_in_raw(storage: R2Storage) -> None:
    changes = load(storage, serving(CHANGES))
    assert [r.old for r in changes.renames] == ["OLDTEST"]
    assert changes.source == SYMBOL_CHANGES_URL
    assert stored(storage) == [RAW_PREFIX + "2026-12-12.csv"]


def test_the_same_list_twice_in_a_day_is_kept_once(storage: R2Storage) -> None:
    load(storage, serving(CHANGES))
    load(storage, serving(CHANGES), run_id="20261212T020000Z-u")
    assert stored(storage) == [RAW_PREFIX + "2026-12-12.csv"]


def test_a_changed_list_later_the_same_day_is_kept_under_its_run_id(storage: R2Storage) -> None:
    load(storage, serving(CHANGES))
    changes = load(storage, serving(NEWER), run_id="20261212T020000Z-u")
    assert len(changes.renames) == 2
    assert stored(storage) == [RAW_PREFIX + "2026-12-12.csv", RAW_PREFIX + "2026-12-12_20261212T020000Z-u.csv"]


@pytest.mark.parametrize("code", [ErrorCode.NSE_UNAVAILABLE, ErrorCode.NSE_ACCESS_DENIED])
def test_an_unreachable_nse_falls_back_to_the_latest_stored_copy(
    storage: R2Storage, code: ErrorCode, capsys: pytest.CaptureFixture[str]
) -> None:
    load(storage, serving(CHANGES), now=NOW - timedelta(days=2))
    changes = load(storage, failing(code))
    assert [r.old for r in changes.renames] == ["OLDTEST"]
    assert changes.source == RAW_PREFIX + "2026-12-10.csv"
    out = capsys.readouterr().out
    assert "stored_changes_used" in out
    assert code.value in out
    assert "2 days old" in out


@pytest.mark.parametrize("code", [ErrorCode.NSE_FILE_MISSING, ErrorCode.NSE_BAD_RESPONSE])
def test_a_moved_or_blocked_list_fails_instead_of_using_an_old_copy(storage: R2Storage, code: ErrorCode) -> None:
    load(storage, serving(CHANGES), now=NOW - timedelta(days=1))
    with pytest.raises(AppError) as info:
        load(storage, failing(code))
    assert info.value.code is code


def test_a_changed_format_fails_and_keeps_the_bytes_in_quarantine(storage: R2Storage) -> None:
    load(storage, serving(CHANGES), now=NOW - timedelta(days=1))
    with pytest.raises(AppError) as info:
        load(storage, serving(b"SYMBOL,NEW NAME\nA,B\n"))
    assert info.value.code is ErrorCode.NSE_FORMAT_UNKNOWN
    quarantined = f"quarantine/nse_reference/{RUN}/symbolchange.csv"
    assert storage.get_bytes(quarantined) == b"SYMBOL,NEW NAME\nA,B\n"
    assert quarantined in info.value.detail


def test_a_stored_copy_past_the_age_limit_is_refused(storage: R2Storage) -> None:
    load(storage, serving(CHANGES), now=NOW - timedelta(days=SYMBOL_CHANGES_MAX_AGE_DAYS + 1))
    with pytest.raises(AppError) as info:
        load(storage, failing(ErrorCode.NSE_UNAVAILABLE))
    assert info.value.code is ErrorCode.NSE_UNAVAILABLE
    assert f"{SYMBOL_CHANGES_MAX_AGE_DAYS + 1} days old" in info.value.detail


def test_no_stored_copy_keeps_nses_error(storage: R2Storage) -> None:
    with pytest.raises(AppError) as info:
        load(storage, failing(ErrorCode.NSE_UNAVAILABLE))
    assert info.value.code is ErrorCode.NSE_UNAVAILABLE


def test_an_unreadable_stored_copy_names_both_problems(storage: R2Storage) -> None:
    storage.put_bytes(RAW_PREFIX + "2026-12-11.csv", b"garbage\n")
    with pytest.raises(AppError) as info:
        load(storage, failing(ErrorCode.NSE_UNAVAILABLE))
    assert info.value.code is ErrorCode.NSE_FORMAT_UNKNOWN
    assert "NSE_UNAVAILABLE" in info.value.detail
    assert "2026-12-11.csv" in info.value.detail


@pytest.mark.parametrize("code", [ErrorCode.LAKE_ACCESS_DENIED, ErrorCode.LAKE_UNAVAILABLE])
def test_a_lake_refusal_while_keeping_the_list_stops(storage: R2Storage, code: ErrorCode) -> None:
    class NoWrites(R2Storage):
        def __init__(self, inner: R2Storage) -> None:
            self.__dict__.update(inner.__dict__)

        def put_bytes(self, key: str, data: bytes, *, overwrite: bool = True) -> None:
            raise AppError(code)

    with pytest.raises(AppError) as info:
        load(NoWrites(storage), serving(CHANGES))
    assert info.value.code is code


def test_the_fallback_uses_the_changed_copy_kept_last(storage: R2Storage) -> None:
    load(storage, serving(CHANGES))
    load(storage, serving(NEWER), run_id="20261212T020000Z-u")
    changes = load(storage, failing(ErrorCode.NSE_UNAVAILABLE))
    assert len(changes.renames) == 2


def test_a_lake_refusal_reading_the_stored_copy_stops(storage: R2Storage) -> None:
    load(storage, serving(CHANGES), now=NOW - timedelta(days=1))

    class NoReads(R2Storage):
        def __init__(self, inner: R2Storage) -> None:
            self.__dict__.update(inner.__dict__)

        def get_bytes(self, key: str) -> bytes:
            raise AppError(ErrorCode.LAKE_ACCESS_DENIED)

    with pytest.raises(AppError) as info:
        load(NoReads(storage), failing(ErrorCode.NSE_UNAVAILABLE))
    assert info.value.code is ErrorCode.LAKE_ACCESS_DENIED
