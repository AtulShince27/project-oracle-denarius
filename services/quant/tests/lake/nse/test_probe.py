import hashlib
from contextlib import nullcontext
from datetime import date

import pytest

from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake.cli import EXIT_FAILED, EXIT_OK, main
from quant.lake.nse.constants import INDEX_LIST_URL
from quant.lake.nse.index_series import Series
from quant.lake.nse.probe import PROBE_DEFAULT_DAYS, probe
from quant.lake.nse.urls import bhavcopy_file
from tests.lake.nse.fixtures import CM_HEADER, CM_ROWS, zipped
from tests.lake.nse.index_site import IndexSite

OLD_DAY = date(2015, 3, 9)
MEMBER_LIST = b"Company Name,Industry,Symbol,Series,ISIN Code\nAlpha,Testing,ALPHATEST,EQ,INE000Z01011\n"
NEW_DAY = date(2026, 12, 10)


def serving(files: dict[str, bytes]) -> "FakeFetch":
    return FakeFetch(files)


class FakeFetch:
    def __init__(self, files: dict[str, bytes]) -> None:
        self.files = files
        self.asked: list[str] = []

    def __call__(self, url: str) -> bytes:
        self.asked.append(url)
        if url not in self.files:
            raise AppError(ErrorCode.NSE_ACCESS_DENIED, f"NSE refused {url}")
        return self.files[url]


def test_probe_fetches_each_day_and_reports_size_and_checksum(capsys: pytest.CaptureFixture[str]) -> None:
    fetch = serving({bhavcopy_file(OLD_DAY).url: b"old", bhavcopy_file(NEW_DAY).url: b"new!"})
    assert probe([OLD_DAY, NEW_DAY], fetch) == EXIT_OK
    out = capsys.readouterr().out
    assert out.count("lake.nse.probe.succeeded") == 2
    assert hashlib.sha256(b"new!").hexdigest() in out


def test_probe_fails_and_names_the_code_when_nse_refuses(capsys: pytest.CaptureFixture[str]) -> None:
    fetch = serving({bhavcopy_file(OLD_DAY).url: b"old"})
    assert probe([OLD_DAY, NEW_DAY], fetch) == EXIT_FAILED
    out = capsys.readouterr().out
    assert "lake.nse.probe.failed" in out
    assert "NSE_ACCESS_DENIED" in out
    assert fetch.asked == [bhavcopy_file(OLD_DAY).url, bhavcopy_file(NEW_DAY).url]


def test_default_days_cover_the_first_year_the_old_format_and_the_new_format() -> None:
    years = {d.year for d in PROBE_DEFAULT_DAYS}
    assert 2006 in years
    assert any(d < date(2024, 7, 8) for d in PROBE_DEFAULT_DAYS if d.year > 2006)
    assert any(d >= date(2024, 7, 8) for d in PROBE_DEFAULT_DAYS)


def test_cli_probe_uses_the_dates_given_and_writes_nothing() -> None:
    fetch = serving({bhavcopy_file(OLD_DAY).url: b"old"})
    code = main(["nse-probe", "--date", "2015-03-09"], fetch_factory=lambda: nullcontext(fetch))
    assert code == EXIT_OK
    assert fetch.asked == [bhavcopy_file(OLD_DAY).url]


def test_cli_probe_without_dates_uses_the_defaults() -> None:
    fetch = serving({bhavcopy_file(d).url: b"x" for d in PROBE_DEFAULT_DAYS})
    assert main(["nse-probe"], fetch_factory=lambda: nullcontext(fetch)) == EXIT_OK
    assert len(fetch.asked) == len(PROBE_DEFAULT_DAYS)


def test_probe_with_parse_reads_each_file_and_reports_rows(capsys: pytest.CaptureFixture[str]) -> None:
    fetch = serving({bhavcopy_file(OLD_DAY).url: zipped(CM_HEADER, *CM_ROWS)})
    assert probe([OLD_DAY], fetch, parse=True) == EXIT_OK
    assert "2 rows" in capsys.readouterr().out


def test_probe_with_parse_fails_on_a_file_it_cannot_read(capsys: pytest.CaptureFixture[str]) -> None:
    fetch = serving({bhavcopy_file(OLD_DAY).url: zipped("NOT,A,BHAVCOPY", "1,2,3")})
    assert probe([OLD_DAY], fetch, parse=True) == EXIT_FAILED
    assert "NSE_FORMAT_UNKNOWN" in capsys.readouterr().out


def test_cli_probe_passes_the_parse_flag_through() -> None:
    fetch = serving({bhavcopy_file(OLD_DAY).url: zipped("NOT,A,BHAVCOPY", "1,2,3")})
    assert (
        main(["nse-probe", "--date", "2015-03-09", "--parse"], fetch_factory=lambda: nullcontext(fetch)) == EXIT_FAILED
    )


def test_probe_with_index_also_asks_the_index_site_for_both_series(
    index_site: IndexSite, capsys: pytest.CaptureFixture[str]
) -> None:
    fetch = serving({bhavcopy_file(OLD_DAY).url: b"old", INDEX_LIST_URL: MEMBER_LIST})
    argv = ["nse-probe", "--date", "2015-03-09", "--index"]
    assert main(argv, fetch_factory=lambda: nullcontext(fetch)) == EXIT_OK
    assert [asked[0] for asked in index_site.asked] == list(Series)
    assert capsys.readouterr().out.count("lake.nse.probe.succeeded") == 4


def test_probe_fails_when_the_index_site_refuses(index_site: IndexSite, capsys: pytest.CaptureFixture[str]) -> None:
    index_site.error = AppError(ErrorCode.NSE_BAD_RESPONSE)
    fetch = serving({bhavcopy_file(OLD_DAY).url: b"old", INDEX_LIST_URL: MEMBER_LIST})
    argv = ["nse-probe", "--date", "2015-03-09", "--index"]
    assert main(argv, fetch_factory=lambda: nullcontext(fetch)) == EXIT_FAILED
    assert "NSE_BAD_RESPONSE" in capsys.readouterr().out


def test_probe_fails_when_nse_s_member_list_is_refused(capsys: pytest.CaptureFixture[str]) -> None:
    fetch = serving({bhavcopy_file(OLD_DAY).url: b"old"})
    argv = ["nse-probe", "--date", "2015-03-09", "--index"]
    assert main(argv, fetch_factory=lambda: nullcontext(fetch)) == EXIT_FAILED
    assert "NIFTY 50 list" in capsys.readouterr().out
