"""Who was in the Nifty 50 on each day: the shipped change list, linking, and the check against NSE's list."""

from collections.abc import Sequence
from dataclasses import replace
from datetime import date, timedelta
from typing import Any

import pytest

from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake.constants import EXIT_FAILED, EXIT_OK, SIZE_STOP_BYTES
from quant.lake.nse import backfill
from quant.lake.nse.backfill import run_id_for
from quant.lake.nse.constants import INDEX_LIST_URL, MEMBERS_KEY
from quant.lake.nse.identity import HistoryRow, Tickers
from quant.lake.nse.index_changes import IndexChange, IndexList, load_index_changes, parse_index_changes
from quant.lake.nse.index_members import Membership, build_memberships, members_state, update_members
from quant.lake.nse.instrument_table import HISTORY_KEY, HISTORY_SCHEMA
from quant.lake.nse.update import Gate, check_latest
from quant.lake.storage import R2Storage
from quant.lake.tables import read_rows, to_parquet
from tests.lake.nse.index_site import IndexSite
from tests.lake.nse.test_backfill import D2015, NOW, no_owner_overrides, sessions, with_changes, zip_for
from tests.lake.nse.test_clean import Fetch

__all__ = ["no_owner_overrides"]

START, CHANGED, LATEST = date(2015, 1, 1), date(2015, 6, 1), date(2015, 12, 31)
SOURCE = "https://example.com/notice.pdf"


def row(instrument: str, symbol: str, first: date = START, last: date = LATEST) -> HistoryRow:
    return HistoryRow(instrument, symbol, None, first, last)


# OLDNAME is renamed NEWNAME in March; GAMMA replaces it in June.
HISTORY = [
    row("IN-A", "ALPHATEST"),
    row("IN-B", "OLDNAME", START, date(2015, 3, 1)),
    row("IN-B", "NEWNAME", date(2015, 3, 2), LATEST),
    row("IN-C", "GAMMATEST"),
]
CHANGE = IndexChange(CHANGED, ("NEWNAME",), ("GAMMATEST",), SOURCE, size=2)
INDEX = IndexList(START, ("ALPHATEST", "OLDNAME"), (CHANGE,))


def refused(index: IndexList, history: Sequence[HistoryRow] = HISTORY) -> str:
    with pytest.raises(AppError) as info:
        build_memberships(index, Tickers(history), LATEST)
    assert info.value.code is ErrorCode.INDEX_MEMBERS_INVALID
    return info.value.detail


def test_the_shipped_list_has_fifty_members_after_every_change_and_names_a_source_for_each() -> None:
    index = load_index_changes()
    assert index.start == date(2010, 1, 4)
    count = len(index.members)
    assert count == 50
    for change in index.changes:
        count += len(change.into) - len(change.out)
        assert count == change.size, change.day
        assert change.source.startswith("https://")
    assert [c.day for c in index.changes if c.size != 50] == [
        date(2016, 4, 1),
        date(2017, 3, 31),
        date(2017, 5, 26),
    ]


def test_a_member_keeps_one_membership_through_a_rename() -> None:
    assert build_memberships(INDEX, Tickers(HISTORY), LATEST) == [
        Membership("IN-A", "ALPHATEST", START, None),
        Membership("IN-B", "OLDNAME", START, date(2015, 5, 31)),
        Membership("IN-C", "GAMMATEST", CHANGED, None),
    ]


def test_a_company_can_leave_and_come_back() -> None:
    back = IndexChange(date(2015, 9, 1), ("GAMMATEST",), ("NEWNAME",), SOURCE, size=2)
    found = build_memberships(IndexList(START, INDEX.members, (CHANGE, back)), Tickers(HISTORY), LATEST)
    assert [(m.valid_from, m.valid_to) for m in found if m.instrument_id == "IN-B"] == [
        (START, date(2015, 5, 31)),
        (date(2015, 9, 1), None),
    ]


def test_a_merged_company_leaves_on_the_day_after_its_last_trade() -> None:
    history = [row("IN-A", "ALPHATEST"), row("IN-B", "OLDNAME", START, date(2015, 5, 29)), row("IN-C", "GAMMATEST")]
    index = IndexList(START, INDEX.members, (IndexChange(CHANGED, ("OLDNAME",), ("GAMMATEST",), SOURCE, size=2),))
    assert build_memberships(index, Tickers(history), LATEST)[1].valid_to == date(2015, 5, 31)


def test_mistakes_in_the_list_are_refused_by_name() -> None:
    twice = IndexChange(CHANGED, ("NEWNAME",), ("ALPHATEST",), SOURCE, size=2)
    not_in = IndexChange(CHANGED, ("GAMMATEST",), ("NEWNAME",), SOURCE, size=2)
    wrong_size = IndexChange(CHANGED, ("NEWNAME",), ("GAMMATEST",), SOURCE, size=3)
    assert "ALPHATEST is already a member" in refused(IndexList(START, INDEX.members, (twice,)))
    assert "GAMMATEST is not a member" in refused(IndexList(START, INDEX.members, (not_in,)))
    assert "2 members" in refused(IndexList(START, INDEX.members, (wrong_size,)))
    assert "NOSUCH" in refused(IndexList(START, ("ALPHATEST", "NOSUCH"), ()))


GOOD = f"""
start = 2015-01-01
members = ["ALPHATEST", "OLDNAME"]
[[change]]
date = 2015-06-01
out = ["NEWNAME"]
in = ["GAMMATEST"]
size = 2
source = "{SOURCE}"
"""


def test_the_list_is_read_from_toml() -> None:
    assert parse_index_changes(GOOD) == INDEX


@pytest.mark.parametrize(
    ("old", "new", "hint"),
    [
        ("start = 2015-01-01", "start = 'soon'", "start"),
        ("start = 2015-01-01", "start = [", "TOML"),
        ("date = 2015-06-01", "date = 2014-06-01", "order"),
        ('out = ["NEWNAME"]', 'out = "NEWNAME"', "out"),
        ('in = ["GAMMATEST"]\n', "", "change 1"),
        (SOURCE, "press release", "source"),
        ("size = 2", 'size = "2"', "size"),
        ("[[change]]", "[[changes]]", "changes"),
    ],
)
def test_a_malformed_list_is_refused(old: str, new: str, hint: str) -> None:
    with pytest.raises(AppError) as info:
        parse_index_changes(GOOD.replace(old, new))
    assert info.value.code is ErrorCode.INDEX_MEMBERS_INVALID
    assert hint in info.value.detail


def nse_list(*symbols: str) -> bytes:
    lines = [f"{symbol} Ltd.,Testing,{symbol},EQ,INE000Z01011" for symbol in symbols]
    return "\n".join(["Company Name,Industry,Symbol,Series,ISIN Code", *lines]).encode()


class ListFetch:
    def __init__(self, answer: bytes | AppError) -> None:
        self.answer = answer

    def __call__(self, url: str) -> bytes:
        assert url == INDEX_LIST_URL
        if isinstance(self.answer, AppError):
            raise self.answer
        return self.answer


def save_history(storage: R2Storage, latest: date) -> None:
    """The instruments table as it stood on `latest`."""
    known = [replace(r, valid_to=min(r.valid_to, latest)) for r in HISTORY if r.valid_from <= latest]
    storage.put_bytes(HISTORY_KEY, to_parquet(known, HISTORY_SCHEMA))


@pytest.fixture
def lake(storage: R2Storage) -> R2Storage:
    save_history(storage, LATEST)
    return storage


def update(
    lake: R2Storage, answer: bytes | AppError, latest: date = LATEST, index: IndexList = INDEX
) -> list[dict[str, Any]]:
    save_history(lake, latest)
    update_members(lake, ListFetch(answer), run_id=run_id_for(NOW), now=NOW, index=index)
    return read_rows(lake, MEMBERS_KEY)


AFTER, BEFORE = nse_list("ALPHATEST", "GAMMATEST"), nse_list("ALPHATEST", "NEWNAME")


def test_the_table_is_written_when_nse_s_own_list_agrees(lake: R2Storage) -> None:
    rows = update(lake, AFTER)
    assert [(r["instrument_id"], r["valid_to"]) for r in rows] == [
        ("IN-A", None),
        ("IN-B", date(2015, 5, 31)),
        ("IN-C", None),
    ]
    assert any("nse_members" in key for key, _ in lake.list_objects("runs/"))
    state = members_state(lake)
    assert state is not None and (state.through, state.checked) == (LATEST, LATEST)


def test_a_change_announced_for_a_later_day_waits_for_it(lake: R2Storage) -> None:
    for days_ahead in (60, 20, 3):  # further ahead than a ticker can be linked, and nearer
        rows = update(lake, BEFORE, CHANGED - timedelta(days=days_ahead))
        assert [(r["symbol"], r["valid_to"]) for r in rows] == [("ALPHATEST", None), ("OLDNAME", None)]


def test_a_forgotten_change_fails_and_leaves_the_old_table(lake: R2Storage) -> None:
    update(lake, AFTER)
    before = lake.get_bytes(MEMBERS_KEY)
    with pytest.raises(AppError) as info:
        update(lake, BEFORE)
    assert info.value.code is ErrorCode.INDEX_MEMBERS_INVALID
    assert "GAMMATEST" in info.value.detail and "NEWNAME" in info.value.detail
    assert "index_changes.toml" in info.value.detail
    assert lake.get_bytes(MEMBERS_KEY) == before


@pytest.mark.parametrize(("days", "other_side"), [(-3, AFTER), (3, BEFORE)])
def test_within_a_week_of_a_change_nse_s_list_may_show_the_other_side_with_a_warning(
    lake: R2Storage, capsys: pytest.CaptureFixture[str], days: int, other_side: bytes
) -> None:
    assert update(lake, other_side, CHANGED + timedelta(days=days))
    assert "lake.nse.members.date_differs" in capsys.readouterr().out


def test_every_changed_row_is_logged_so_a_rewritten_past_is_seen(
    lake: R2Storage, capsys: pytest.CaptureFixture[str]
) -> None:
    update(lake, AFTER)
    assert "lake.nse.members.changed" not in capsys.readouterr().out
    earlier = IndexList(START, INDEX.members, (replace(CHANGE, day=date(2015, 4, 1)),))
    update(lake, AFTER, index=earlier)
    out = capsys.readouterr().out
    assert "lake.nse.members.changed" in out
    assert "+ GAMMATEST 2015-04-01 to now" in out and "- GAMMATEST 2015-06-01 to now" in out


def test_a_split_off_company_is_a_warning_until_it_has_stayed_too_long(
    lake: R2Storage, capsys: pytest.CaptureFixture[str]
) -> None:
    extra = nse_list("ALPHATEST", "GAMMATEST", "SPINOFF")
    first = LATEST - timedelta(days=100)
    assert len(update(lake, extra, first)) == 3
    out = capsys.readouterr().out
    assert "lake.nse.members.extra_listed" in out and "SPINOFF" in out
    update(lake, extra, first + timedelta(days=60))
    with pytest.raises(AppError, match="SPINOFF"):
        update(lake, extra, first + timedelta(days=61))


def test_an_unreachable_list_is_a_warning_only_while_the_last_check_is_recent(
    lake: R2Storage, capsys: pytest.CaptureFixture[str]
) -> None:
    unreachable = AppError(ErrorCode.NSE_UNAVAILABLE)
    with pytest.raises(AppError):
        update(lake, unreachable)  # never checked at all
    first = LATEST - timedelta(days=60)
    update(lake, AFTER, first)
    assert len(update(lake, unreachable, first + timedelta(days=30))) == 3
    assert "lake.nse.members.list_unchecked" in capsys.readouterr().out
    state = members_state(lake)
    assert state is not None and state.checked == first
    with pytest.raises(AppError):
        update(lake, unreachable, first + timedelta(days=31))


def test_a_list_in_a_new_layout_fails(lake: R2Storage) -> None:
    with pytest.raises(AppError) as info:
        update(lake, b"Name,Ticker\nAlpha,ALPHATEST\n")
    assert info.value.code is ErrorCode.NSE_FORMAT_UNKNOWN


def test_a_full_lake_writes_nothing(lake: R2Storage) -> None:
    with pytest.raises(AppError) as info:
        update_members(
            lake, ListFetch(b""), run_id=run_id_for(NOW), now=NOW, index=INDEX, measure=lambda: SIZE_STOP_BYTES
        )
    assert info.value.code is ErrorCode.LAKE_STORAGE_FULL


def run_2015(storage: R2Storage) -> int:
    fetch = with_changes(Fetch({D2015: zip_for(D2015)}))
    return backfill.rebuild_and_link(
        [2015], storage, fetch, now=NOW, sessions_for=sessions, overrides=[], index_fetch=IndexSite()
    )


def test_a_failed_members_step_fails_the_run_and_the_next_one_tries_again(
    storage: R2Storage, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*args: object, **kwargs: object) -> None:
        raise AppError(ErrorCode.INDEX_MEMBERS_INVALID)

    with monkeypatch.context() as patch:
        patch.setattr(backfill, "update_members", broken)
        assert run_2015(storage) == EXIT_FAILED
    assert "lake.nse.members.failed" in capsys.readouterr().out
    assert check_latest(storage, Fetch({}), D2015, if_published=True) is Gate.GO
    assert run_2015(storage) == EXIT_OK
    assert check_latest(storage, Fetch({}), D2015, if_published=True) is Gate.NOTHING_NEW


def test_the_real_step_runs_against_the_instruments_the_run_just_built(
    storage: R2Storage, monkeypatch: pytest.MonkeyPatch
) -> None:
    index = IndexList(D2015, ("ALPHATEST",), ())

    def real(store: R2Storage, fetch: Any, **kwargs: Any) -> None:
        update_members(store, ListFetch(nse_list("ALPHATEST")), **kwargs, index=index)

    monkeypatch.setattr(backfill, "update_members", real)
    assert run_2015(storage) == EXIT_OK
    assert [r["symbol"] for r in read_rows(storage, MEMBERS_KEY)] == ["ALPHATEST"]
