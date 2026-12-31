"""Building the corporate actions: notices NSE drops, rule changes, the owner's fixes and rights prices."""

import io
import zipfile
from datetime import date

import pytest

from quant.lake.nse import action_table, notice_table
from quant.lake.nse.action_fixes import parse_action_fixes
from quant.lake.nse.constants import ACTION_REVIEWS_KEY, ACTIONS_KEY
from quant.lake.nse.urls import pr_file
from quant.lake.storage import R2Storage
from tests.lake.nse.fixtures import zipped
from tests.lake.nse.test_action_table import D2014, LATER_RUN, MON, TUE, WED, lake, purposes, rows, store_pr, update
from tests.lake.nse.test_backfill import no_owner_overrides
from tests.lake.nse.test_pr_files import BC_HEADER

__all__ = ["lake", "no_owner_overrides"]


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


def test_a_consolidation_withdrawn_before_its_record_date_is_for_review(lake: R2Storage) -> None:
    line = f"EQ,ALPHATEST,Alpha Test Ltd,{WED:%d/%m/%Y}, , , , , ,CNSLDATNRE1 TO RS10"
    monday = f"EQ,ALPHATEST,Alpha Test Ltd, , , ,{MON:%d/%m/%Y}, , ,DIV - RS 2 PER SH"
    lake.put_bytes(pr_file(MON).raw_key, zipped(BC_HEADER, monday, line, member="Bc090315.csv"))
    update(lake, [2015])
    assert WED not in [day for day, _ in purposes(lake)]
    lake.put_bytes(pr_file(TUE).raw_key, zipped(BC_HEADER, line, member="Bc100315.csv"))
    update(lake, [2015], LATER_RUN)
    assert (WED, "CNSLDATNRE1 TO RS10") in purposes(lake)


def test_a_finished_year_read_by_older_rules_is_read_again(lake: R2Storage, monkeypatch: pytest.MonkeyPatch) -> None:
    with monkeypatch.context() as older:
        older.setattr(notice_table, "NOTICE_RULES_VERSION", 1)
        update(lake, [2015])
    store_pr(lake, D2014, [(D2014, "BONUS 5:1")])
    update(lake, [2015], LATER_RUN)
    assert purposes(lake)[0] == (D2014, "BONUS 5:1")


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
