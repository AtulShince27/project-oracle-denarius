"""NSE's daily PR files (the day's corporate actions among them), kept whole in raw/ from 2010."""

from datetime import date

import pytest

from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake.constants import EXIT_FAILED, EXIT_OK
from quant.lake.nse.constants import PR_START
from quant.lake.nse.pr_files import collect_pr_files
from quant.lake.nse.urls import pr_file
from quant.lake.storage import R2Storage
from tests.lake.nse.fixtures import zipped
from tests.lake.nse.test_backfill import no_owner_overrides

__all__ = ["no_owner_overrides"]  # autouse: the shipped overrides name real listings these tests do not have

MON, TUE, WED = date(2015, 3, 9), date(2015, 3, 10), date(2015, 3, 11)
BC_HEADER = "SERIES,SYMBOL,SECURITY,RECORD_DT,BC_STRT_DT,BC_END_DT,EX_DT,ND_STRT_DT,ND_END_DT,PURPOSE"


def pr_zip(day: date) -> bytes:
    """A made-up PR zip: one Bc file with an invented action (real NSE files never go into git)."""
    return zipped(
        BC_HEADER, "EQ,ALPHATEST,Alpha Test Ltd, , , ,12/03/2015, , ,DIV - RS 2 PER SH", member=f"Bc{day:%d%m%y}.csv"
    )


class PrFetch:
    """NSE as seen from here: a PR file for some days, a set error for others, nothing for the rest."""

    def __init__(self, days: list[date], errors: dict[date, ErrorCode] | None = None) -> None:
        self.files = {pr_file(d).url: pr_zip(d) for d in days}
        self.errors = {pr_file(d).url: code for d, code in (errors or {}).items()}
        self.asked: list[str] = []

    def __call__(self, url: str) -> bytes:
        self.asked.append(url)
        if url in self.errors:
            raise AppError(self.errors[url])
        if url not in self.files:
            raise AppError(ErrorCode.NSE_FILE_MISSING, f"no file at {url}")
        return self.files[url]


def raw_keys(storage: R2Storage) -> list[str]:
    return sorted(key for key, _ in storage.list_objects("raw/nse/pr/"))


def test_a_day_s_pr_file_has_nse_s_name_address_and_a_dated_raw_key() -> None:
    file = pr_file(MON)
    assert file.name == "PR090315.zip"
    assert file.url == "https://nsearchives.nseindia.com/archives/equities/bhavcopy/pr/PR090315.zip"
    assert file.raw_key == "raw/nse/pr/2015/03/PR090315.zip"


def test_each_session_s_file_is_stored_whole_in_raw(storage: R2Storage) -> None:
    result = collect_pr_files(storage, PrFetch([MON, TUE]), [MON, TUE], latest=TUE)
    assert result.exit_code == EXIT_OK
    assert raw_keys(storage) == ["raw/nse/pr/2015/03/PR090315.zip", "raw/nse/pr/2015/03/PR100315.zip"]
    assert storage.get_bytes(pr_file(MON).raw_key) == pr_zip(MON)
    assert (result.stored, result.existed) == (2, 0)
    assert result.bytes == len(pr_zip(MON)) + len(pr_zip(TUE))


def test_days_before_nse_s_first_pr_file_are_not_asked_for(storage: R2Storage) -> None:
    before = date(2009, 12, 31)
    assert before < PR_START
    fetch = PrFetch([PR_START])
    result = collect_pr_files(storage, fetch, [before, PR_START], latest=PR_START)
    assert fetch.asked == [pr_file(PR_START).url]
    assert result.exit_code == EXIT_OK


def test_a_stored_file_is_not_downloaded_again(storage: R2Storage) -> None:
    collect_pr_files(storage, PrFetch([MON]), [MON], latest=MON)
    fetch = PrFetch([MON])
    result = collect_pr_files(storage, fetch, [MON], latest=MON)
    assert fetch.asked == []
    assert (result.stored, result.existed) == (0, 1)


def test_the_latest_session_s_file_not_yet_posted_is_a_warning_and_the_next_run_fetches_it(
    storage: R2Storage, capsys: pytest.CaptureFixture[str]
) -> None:
    result = collect_pr_files(storage, PrFetch([MON]), [MON, TUE], latest=TUE)
    assert result.exit_code == EXIT_OK
    assert result.missing == [TUE]
    out = capsys.readouterr().out
    assert "lake.nse.pr.year_finished" in out and "warning" in out
    assert collect_pr_files(storage, PrFetch([TUE]), [MON, TUE], latest=TUE).stored == 1


def test_an_older_session_with_no_file_fails_the_run(storage: R2Storage) -> None:
    result = collect_pr_files(storage, PrFetch([TUE]), [MON, TUE], latest=TUE)
    assert result.exit_code == EXIT_FAILED
    assert result.missing == [MON]


def test_a_day_nse_answers_badly_fails_the_run_but_the_other_days_are_stored(storage: R2Storage) -> None:
    fetch = PrFetch([MON, WED], errors={TUE: ErrorCode.NSE_BAD_RESPONSE})
    result = collect_pr_files(storage, fetch, [MON, TUE, WED], latest=WED)
    assert result.exit_code == EXIT_FAILED
    assert result.failed == [TUE]
    assert len(raw_keys(storage)) == 2


def test_a_body_that_is_not_a_zip_is_never_stored(storage: R2Storage) -> None:
    fetch = PrFetch([])
    fetch.files[pr_file(MON).url] = b"<html>blocked</html>"
    result = collect_pr_files(storage, fetch, [MON], latest=MON)
    assert result.failed == [MON]
    assert raw_keys(storage) == []


def test_a_lake_that_refuses_stops_at_once(storage: R2Storage) -> None:
    class Refusing(R2Storage):
        def put_bytes(self, key: str, data: bytes, *, overwrite: bool = True) -> None:
            raise AppError(ErrorCode.LAKE_ACCESS_DENIED)

    refusing = Refusing(storage._client, storage._bucket)
    with pytest.raises(AppError) as caught:
        collect_pr_files(refusing, PrFetch([MON, TUE]), [MON, TUE], latest=TUE)
    assert caught.value.code is ErrorCode.LAKE_ACCESS_DENIED


def test_a_full_bucket_stops_before_anything_is_downloaded(storage: R2Storage) -> None:
    from quant.lake.constants import SIZE_STOP_BYTES

    fetch = PrFetch([MON])
    with pytest.raises(AppError) as caught:
        collect_pr_files(storage, fetch, [MON], latest=MON, measure=lambda: SIZE_STOP_BYTES)
    assert caught.value.code is ErrorCode.LAKE_STORAGE_FULL
    assert fetch.asked == []


def test_each_year_logs_what_it_stored_and_its_size(storage: R2Storage, capsys: pytest.CaptureFixture[str]) -> None:
    collect_pr_files(storage, PrFetch([MON, TUE]), [MON, TUE], latest=TUE)
    line = next(line for line in capsys.readouterr().out.splitlines() if "lake.nse.pr.year_finished" in line)
    assert "2015: 2 PR files stored, 0 already stored" in line
    assert f"bytes={len(pr_zip(MON)) + len(pr_zip(TUE))}" in line


def test_the_backfill_also_keeps_each_session_s_pr_file(storage: R2Storage) -> None:
    from contextlib import nullcontext

    from quant.lake.cli import main
    from tests.lake.nse.test_backfill import D2015, sessions, with_changes, zip_for
    from tests.lake.nse.test_clean import Fetch

    fetch = with_changes(Fetch({D2015: zip_for(D2015)}))
    code = main(
        ["nse-backfill", "--from-year", "2015", "--to-year", "2015"],
        fetch_factory=lambda: nullcontext(fetch),
        lake_factory=lambda: storage,
        sessions_for=sessions,
    )
    assert code == EXIT_OK
    assert raw_keys(storage) == [pr_file(D2015).raw_key]


def test_the_update_goes_ahead_until_the_latest_session_s_pr_file_is_stored(storage: R2Storage) -> None:
    from quant.lake.nse.update import Gate, check_latest
    from tests.lake.nse.test_backfill import D2015
    from tests.lake.nse.test_update import seeded

    seeded(storage)
    storage.delete(pr_file(D2015).raw_key)
    assert check_latest(storage, PrFetch([]), D2015, if_published=False) is Gate.GO
    collect_pr_files(storage, PrFetch([D2015]), [D2015], latest=D2015)
    assert check_latest(storage, PrFetch([]), D2015, if_published=False) is Gate.NOTHING_NEW
