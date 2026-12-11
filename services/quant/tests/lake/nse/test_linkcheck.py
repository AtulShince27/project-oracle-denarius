from contextlib import nullcontext
from datetime import date

import pytest

from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake.cli import EXIT_FAILED, EXIT_OK, main
from quant.lake.nse.constants import REVIEW_LOG_PER_KIND, SYMBOL_CHANGES_URL
from quant.lake.nse.linkcheck import link_check
from quant.lake.nse.urls import bhavcopy_file
from tests.lake.nse.fixtures import CM_HEADER, zipped

MON, TUE = date(2015, 3, 9), date(2015, 3, 10)
CHANGES = b"NAME OF THE COMPANY,OLD SYMBOL,NEW SYMBOL,EFFECTIVE DATE\nAlpha Test,OLDTEST,NEWTEST,10-MAR-2015\n"


def day_file(day: date, *symbols: str, isin: str = "") -> bytes:
    stamp = f"{day:%d}-{('JAN', 'FEB', 'MAR')[day.month - 1]}-{day:%Y}"
    return zipped(CM_HEADER, *(f"{s},EQ,1,1,1,1,1,1,1,1,{stamp},1,{isin}," for s in symbols))


class FakeFetch:
    def __init__(self, files: dict[str, bytes]) -> None:
        self.files = files

    def __call__(self, url: str) -> bytes:
        if url not in self.files:
            raise AppError(ErrorCode.NSE_FILE_MISSING, f"no file at {url}")
        return self.files[url]


def serving(days: dict[date, bytes], changes: bytes | None = CHANGES) -> FakeFetch:
    files = {bhavcopy_file(d).url: data for d, data in days.items()}
    if changes is not None:
        files[SYMBOL_CHANGES_URL] = changes
    return FakeFetch(files)


def test_links_a_range_and_reports_instruments_and_reviews(capsys: pytest.CaptureFixture[str]) -> None:
    fetch = serving({MON: day_file(MON, "OLDTEST", "STEADY"), TUE: day_file(TUE, "NEWTEST", "STEADY")})
    assert link_check([MON, TUE], fetch) == EXIT_OK
    out = capsys.readouterr().out
    assert "lake.nse.link.succeeded" in out
    assert "2 of 2 days, 3 listings, 2 instruments, 0 to review" in out


def test_a_day_that_fails_is_reported_and_the_rest_still_link(capsys: pytest.CaptureFixture[str]) -> None:
    fetch = serving({TUE: day_file(TUE, "STEADY")})
    assert link_check([MON, TUE], fetch) == EXIT_FAILED
    out = capsys.readouterr().out
    assert "lake.nse.link.day_failed" in out
    assert "NSE_FILE_MISSING" in out
    assert "1 of 2 days, 1 listings, 1 instruments" in out


def test_when_no_day_can_be_read_the_run_fails_without_a_summary(capsys: pytest.CaptureFixture[str]) -> None:
    assert link_check([MON, TUE], serving({})) == EXIT_FAILED
    assert "lake.nse.link.succeeded" not in capsys.readouterr().out


def test_without_the_symbol_change_list_the_run_fails(capsys: pytest.CaptureFixture[str]) -> None:
    fetch = serving({MON: day_file(MON, "STEADY")}, changes=None)
    assert link_check([MON], fetch) == EXIT_FAILED
    assert "symbolchange.csv" in capsys.readouterr().out


def test_review_items_are_logged_up_to_a_limit_per_kind_so_no_kind_hides_another(
    capsys: pytest.CaptureFixture[str],
) -> None:
    many = REVIEW_LOG_PER_KIND + 3
    changes = CHANGES + b"".join(f"X,GONE{i},NOWHERE{i},10-MAR-2015\n".encode() for i in range(many))
    files = {MON: day_file(MON, "STEADY", "GAPPY"), TUE: day_file(TUE, "STEADY")}
    wed = date(2015, 3, 11)
    files[wed] = day_file(wed, "STEADY", "GAPPY", isin="")
    fetch = serving(files, changes)
    assert link_check([MON, TUE, wed], fetch) == EXIT_OK
    out = capsys.readouterr().out
    assert f"rename_not_matched {many + 1}" in out
    assert out.count("kind=rename_not_matched") == REVIEW_LOG_PER_KIND
    assert f"and {many + 1 - REVIEW_LOG_PER_KIND} more" in out


def test_cli_links_the_sessions_between_two_dates() -> None:
    fetch = serving({MON: day_file(MON, "STEADY"), TUE: day_file(TUE, "STEADY")})
    argv = ["nse-link", "--from", "2015-03-09", "--to", "2015-03-10"]
    assert main(argv, fetch_factory=lambda: nullcontext(fetch)) == EXIT_OK


def test_an_empty_range_says_so(capsys: pytest.CaptureFixture[str]) -> None:
    assert link_check([], serving({})) == EXIT_FAILED
    assert "lake.nse.link.no_sessions" in capsys.readouterr().out


def test_a_partial_run_is_not_reported_as_succeeded_and_says_how_many_days(capsys: pytest.CaptureFixture[str]) -> None:
    fetch = serving({TUE: day_file(TUE, "STEADY")})
    assert link_check([MON, TUE], fetch) == EXIT_FAILED
    out = capsys.readouterr().out
    assert "lake.nse.link.partial" in out
    assert "lake.nse.link.succeeded" not in out
    assert "1 of 2 days" in out


def test_a_missing_day_stays_a_gap_and_is_never_bridged(capsys: pytest.CaptureFixture[str]) -> None:
    wed = date(2015, 3, 11)
    files = {MON: day_file(MON, "GAPPY", isin="INE000Z01011"), wed: day_file(wed, "GAPPY", isin="INE000Z01029")}
    assert link_check([MON, TUE, wed], serving(files)) == EXIT_FAILED
    out = capsys.readouterr().out
    assert "2 instruments" in out
    assert "symbol_reused_after_gap" in out


def test_a_failed_symbol_change_list_has_its_own_event(capsys: pytest.CaptureFixture[str]) -> None:
    assert link_check([MON], serving({MON: day_file(MON, "STEADY")}, changes=None)) == EXIT_FAILED
    assert "lake.nse.link.renames_failed" in capsys.readouterr().out


def test_cli_refuses_a_range_that_ends_before_it_starts() -> None:
    with pytest.raises(SystemExit):
        main(["nse-link", "--from", "2015-03-10", "--to", "2015-03-09"], fetch_factory=lambda: nullcontext(serving({})))
