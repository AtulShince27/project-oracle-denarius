"""Building clean/corporate_actions/ from the PR files in raw/, and its place in the update."""

import io
import zipfile
from collections.abc import Sequence
from datetime import date
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake.constants import EXIT_FAILED, EXIT_OK, SIZE_STOP_BYTES
from quant.lake.nse import action_table, backfill, notice_table
from quant.lake.nse.action_fixes import parse_action_fixes
from quant.lake.nse.action_table import ActionTableResult, actions_through, update_actions
from quant.lake.nse.constants import ACTION_REVIEWS_KEY, ACTIONS_KEY, NOTICES_KEY_TEMPLATE
from quant.lake.nse.instrument_table import HISTORY_KEY, HISTORY_SCHEMA
from quant.lake.nse.update import Gate, check_latest
from quant.lake.nse.urls import pr_file
from quant.lake.storage import R2Storage
from tests.lake.nse.fixtures import zipped
from tests.lake.nse.index_site import IndexSite
from tests.lake.nse.test_backfill import D2015, NOW, no_owner_overrides, sessions, with_changes, zip_for
from tests.lake.nse.test_clean import Fetch
from tests.lake.nse.test_pr_files import BC_HEADER

__all__ = ["no_owner_overrides"]


@pytest.fixture(autouse=True)
def no_action_fixes(monkeypatch: pytest.MonkeyPatch) -> None:
    """The shipped fixes name real companies that these made-up days do not have."""
    monkeypatch.setattr(action_table, "load_action_fixes", list)


D2014, MON, TUE, WED = date(2014, 12, 31), date(2015, 3, 9), date(2015, 3, 10), date(2015, 3, 11)
RUN = "20261211T120000Z-aaaaaaaa"
LATER_RUN = "20261212T120000Z-bbbbbbbb"


def calendar(first: date, last: date) -> list[date]:
    """These made-up days are the only sessions there are."""
    return [day for day in (D2014, MON, TUE, WED, date(2015, 3, 12)) if first <= day <= last]


def update(storage: R2Storage, years: list[int], run_id: str = RUN) -> ActionTableResult:
    return update_actions(storage, years, run_id=run_id, now=NOW, calendar=calendar)


def store_pr(storage: R2Storage, day: date, rows: Sequence[tuple[date, str]] | None) -> None:
    """One day's made-up PR zip: (ex-date, purpose) rows for ALPHATEST; None = NSE's empty file."""
    lines = [f"EQ,ALPHATEST,Alpha Test Ltd, , , ,{ex:%d/%m/%Y}, , ,{purpose}" for ex, purpose in rows or []]
    content = [""] if rows is None else [BC_HEADER, *lines]
    storage.put_bytes(pr_file(day).raw_key, zipped(*content, member=f"Bc{day:%d%m%y}.csv"))


def store_history(storage: R2Storage) -> None:
    row = dict(
        instrument_id="IN-ALPHA", symbol="ALPHATEST", isin=None, valid_from=date(2014, 1, 1), valid_to=WED, series=None
    )
    buffer = io.BytesIO()
    pq.write_table(pa.Table.from_pylist([row], schema=HISTORY_SCHEMA), buffer)
    storage.put_bytes(HISTORY_KEY, buffer.getvalue())


def rows(storage: R2Storage, key: str) -> list[dict[str, Any]]:
    return pq.read_table(io.BytesIO(storage.get_bytes(key))).to_pylist()


def purposes(storage: R2Storage) -> list[tuple[date, str]]:
    return [(row["ex_date"], row["purpose"]) for row in rows(storage, ACTIONS_KEY)]


@pytest.fixture
def lake(storage: R2Storage) -> R2Storage:
    store_history(storage)
    store_pr(storage, D2014, [(D2014, "BONUS 1:1"), (MON, "DIV - RS 9 PER SH")])
    store_pr(storage, MON, [(MON, "DIV - RS 2 PER SH"), (TUE, "DIV - RS 8 PER SH")])
    store_pr(storage, TUE, [(TUE, "DIV - RS 3 PER SH"), (TUE, "BONUS 1.5:1"), (WED, "BONUS 1:2")])
    return storage


def test_actions_come_from_every_year_each_from_its_ex_date_s_own_file(lake: R2Storage) -> None:
    result = update(lake, [2014, 2015])
    assert purposes(lake) == [
        (D2014, "BONUS 1:1"),
        (MON, "DIV - RS 2 PER SH"),  # not the 9 rupees listed in December
        (TUE, "DIV - RS 3 PER SH"),
    ]
    assert [row["reason"] for row in rows(lake, ACTION_REVIEWS_KEY)] == ["unclear"]
    assert (result.actions, result.reviews) == (3, {"unclear": 1})


def test_years_never_read_before_are_filled_in_without_asking(lake: R2Storage) -> None:
    update(lake, [2015])
    assert len(purposes(lake)) == 3
    assert {key for key, _ in lake.list_objects("clean/corporate_actions/")} == {
        ACTIONS_KEY,
        ACTION_REVIEWS_KEY,
        NOTICES_KEY_TEMPLATE.format(year=2014),
        NOTICES_KEY_TEMPLATE.format(year=2015),
    }


def test_a_finished_year_is_not_read_again(lake: R2Storage) -> None:
    update(lake, [2015])
    store_pr(lake, D2014, [(D2014, "BONUS 5:1")])
    update(lake, [2015], LATER_RUN)
    assert purposes(lake)[0] == (D2014, "BONUS 1:1")


def test_an_action_nse_drops_only_on_its_ex_date_still_happened(lake: R2Storage) -> None:
    # In 2022-23 NSE left actions out of the ex-date's own file when the record date was the same day.
    store_pr(lake, WED, [(date(2015, 3, 12), "BONUS 9:1")])
    update(lake, [2015])
    assert (WED, "BONUS 1:2") in purposes(lake)


def test_a_dropped_bonus_counts_although_nse_still_lists_the_meeting_that_day(lake: R2Storage) -> None:
    store_pr(lake, TUE, [(TUE, "DIV - RS 3 PER SH"), (WED, "BONUS 1:2"), (WED, "DIV - RS 7 PER SH")])
    store_pr(lake, WED, [(WED, "ANNUAL GENERAL MEETING"), (WED, "DIV - RS 6 PER SH")])
    update(lake, [2015])
    # The dividend was reworded, so its last wording counts; nothing replaced the bonus.
    assert sorted(p for day, p in purposes(lake) if day == WED) == ["BONUS 1:2", "DIV - RS 6 PER SH"]


def test_an_unclear_notice_on_the_ex_date_is_reviewed_not_replaced_by_older_terms(lake: R2Storage) -> None:
    store_pr(lake, WED, [(WED, "BONUS 1.5:2")])
    update(lake, [2015])
    assert WED not in [day for day, _ in purposes(lake)]
    assert [row["ex_date"] for row in rows(lake, ACTION_REVIEWS_KEY)] == [TUE, WED]


def test_an_action_nse_drops_earlier_was_withdrawn(lake: R2Storage) -> None:
    store_pr(lake, MON, [(MON, "DIV - RS 2 PER SH"), (WED, "BONUS 7:1")])
    store_pr(lake, TUE, [(TUE, "DIV - RS 3 PER SH")])
    store_pr(lake, WED, [(WED, "ANNUAL GENERAL MEETING")])
    update(lake, [2015])
    assert [day for day, _ in purposes(lake)] == [D2014, MON, TUE]


def test_a_finished_year_read_by_older_rules_is_read_again(lake: R2Storage, monkeypatch: pytest.MonkeyPatch) -> None:
    with monkeypatch.context() as older:
        older.setattr(notice_table, "NOTICE_RULES_VERSION", 1)
        update(lake, [2015])
    store_pr(lake, D2014, [(D2014, "BONUS 5:1")])
    update(lake, [2015], LATER_RUN)
    assert purposes(lake)[0] == (D2014, "BONUS 5:1")


def test_an_empty_nse_file_falls_back_to_the_session_before_it(
    lake: R2Storage, capsys: pytest.CaptureFixture[str]
) -> None:
    store_pr(lake, TUE, None)
    update(lake, [2015])
    assert purposes(lake)[-1] == (TUE, "DIV - RS 8 PER SH")
    assert "lake.nse.actions.empty_file" in capsys.readouterr().out


def test_a_missing_file_leaves_a_gap_the_gate_can_see_never_stale_terms(
    lake: R2Storage, capsys: pytest.CaptureFixture[str]
) -> None:
    lake.delete(pr_file(TUE).raw_key)
    store_pr(lake, WED, [(WED, "BONUS 1:2")])
    update(lake, [2015])
    assert [day for day, _ in purposes(lake)] == [D2014, MON, WED]  # Tuesday's 8 rupees stood in Monday's file only
    assert actions_through(lake) == MON
    out = capsys.readouterr().out
    assert "lake.nse.actions.files_missing" in out and "2015-03-10" in out
    store_pr(lake, TUE, [(TUE, "DIV - RS 3 PER SH")])
    update(lake, [2015], LATER_RUN)
    assert (TUE, "DIV - RS 3 PER SH") in purposes(lake)
    assert actions_through(lake) == WED


def test_a_finished_year_is_read_again_when_raw_has_more_files_than_before(lake: R2Storage) -> None:
    lake.delete(pr_file(MON).raw_key)
    update(lake, [2015])
    store_pr(lake, MON, [(MON, "DIV - RS 2 PER SH")])
    update(lake, [2014], LATER_RUN)  # 2015 is not asked for
    assert (MON, "DIV - RS 2 PER SH") in purposes(lake)


def test_an_action_first_listed_after_its_ex_date_is_for_review(lake: R2Storage) -> None:
    lines = f"EQ,BETATEST,Beta Test Ltd, , , ,{TUE:%d/%m/%Y}, , ,BONUS 7:1"
    lake.put_bytes(pr_file(WED).raw_key, zipped(BC_HEADER, lines, member="Bc110315.csv"))
    update(lake, [2015])
    late = [row for row in rows(lake, ACTION_REVIEWS_KEY) if row["reason"] == "listed_late"]
    assert [(row["symbol"], row["ex_date"]) for row in late] == [("BETATEST", TUE)]


def test_an_empty_first_file_of_a_year_falls_back_to_the_year_before(lake: R2Storage) -> None:
    store_pr(lake, MON, None)
    update(lake, [2015])
    assert (MON, "DIV - RS 9 PER SH") in purposes(lake)


def test_the_owner_s_fixes_are_applied(lake: R2Storage, monkeypatch: pytest.MonkeyPatch) -> None:
    event = 'symbol = "ALPHATEST", ex_date = 2015-03-10, kind = "bonus", new = 3, held = 2'
    fix = f'[[action]]\nreason = "NSE wrote 1.5:1"\nevents = [{{ {event} }}]\n'
    monkeypatch.setattr(action_table, "load_action_fixes", lambda: parse_action_fixes(fix))
    result = update(lake, [2015])
    assert result.reviews == {}
    (bonus,) = [row for row in rows(lake, ACTIONS_KEY) if (row["ex_date"], row["kind"]) == (TUE, "bonus")]
    assert (bonus["new"], bonus["held"], bonus["source"]) == (3, 2, "owner")


@pytest.mark.parametrize("listed_on", [TUE, MON])
def test_rights_get_their_price_from_the_newest_or_the_ex_date_s_own_file(lake: R2Storage, listed_on: date) -> None:
    face = "Trade Date,Symbol,Series,Face Value(Rs.)\n01 JAN 2025,ALPHATEST,EQ, 10.00"
    for day in (MON, TUE):
        notices = f"{BC_HEADER}\nEQ,ALPHATEST,Alpha, , , ,{MON:%d/%m/%Y}, , ,RIGHTS 1:4 @ PRM RS 40/-"
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr(f"Bc{day:%d%m%y}.csv", notices)
            if day == listed_on:
                archive.writestr(f"mcap{day:%d%m%Y}.csv", face)
        lake.put_bytes(pr_file(day).raw_key, buffer.getvalue())
    update(lake, [2015])
    (rights,) = [row for row in rows(lake, ACTIONS_KEY) if row["kind"] == "rights"]
    assert rights["issue_price"] == 50


def test_the_table_knows_which_session_it_reaches(lake: R2Storage) -> None:
    assert actions_through(lake) is None
    update(lake, [2015])
    assert actions_through(lake) == TUE


def test_the_old_tables_are_kept_as_a_snapshot_and_the_run_is_recorded(lake: R2Storage) -> None:
    update(lake, [2015])
    old = lake.get_bytes(ACTIONS_KEY)
    store_pr(lake, WED, [(WED, "BONUS 1:2")])
    update_actions(lake, [2015], run_id=LATER_RUN, now=NOW, calendar=calendar)
    assert lake.get_bytes(f"snapshots/{LATER_RUN}/{ACTIONS_KEY}") == old
    assert len([key for key, _ in lake.list_objects("runs/") if "nse_actions" in key]) == 2


def test_a_full_lake_writes_nothing(lake: R2Storage) -> None:
    with pytest.raises(AppError) as info:
        update_actions(lake, [2015], run_id=RUN, now=NOW, measure=lambda: SIZE_STOP_BYTES)
    assert info.value.code is ErrorCode.LAKE_STORAGE_FULL
    assert list(lake.list_objects("clean/corporate_actions/")) == []


def test_with_no_pr_file_stored_yet_there_is_nothing_to_build(
    storage: R2Storage, capsys: pytest.CaptureFixture[str]
) -> None:
    assert update_actions(storage, [2009], run_id=RUN, now=NOW).actions == 0
    assert list(storage.list_objects("clean/")) == []
    assert "lake.nse.actions.no_files" in capsys.readouterr().out


def run_all(storage: R2Storage) -> int:
    fetch = with_changes(Fetch({D2015: zip_for(D2015)}))
    return backfill.rebuild_and_link(
        [2015], storage, fetch, now=NOW, sessions_for=sessions, overrides=[], index_fetch=IndexSite()
    )


def test_the_update_builds_the_actions_after_the_pr_files(storage: R2Storage) -> None:
    assert run_all(storage) == EXIT_OK
    assert actions_through(storage) == D2015


def test_a_failed_actions_step_fails_the_run_is_logged_once_and_retried(
    storage: R2Storage, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*args: object, **kwargs: object) -> object:
        raise AppError(ErrorCode.NSE_FORMAT_UNKNOWN, "PR file of 2015-03-09: line 2 has no readable dates")

    with monkeypatch.context() as patch:
        patch.setattr(backfill, "update_actions", broken)
        assert run_all(storage) == EXIT_FAILED
    out = capsys.readouterr().out
    assert out.count("lake.nse.actions.failed") == 1
    assert "code=NSE_FORMAT_UNKNOWN" in out
    assert check_latest(storage, Fetch({}), D2015, if_published=True) is Gate.GO  # the next run tries again
    assert run_all(storage) == EXIT_OK
    assert check_latest(storage, Fetch({}), D2015, if_published=True) is Gate.NOTHING_NEW
