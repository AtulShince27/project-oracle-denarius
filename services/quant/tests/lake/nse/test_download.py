from collections.abc import Callable

import httpx2
import pytest

from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake.nse.constants import MAX_RETRIES, REQUEST_INTERVAL_S, TIMEOUT_S, USER_AGENT, ZIP_MAGIC
from quant.lake.nse.download import NseDownloader, make_http_client

URL = "https://nsearchives.nseindia.com/content/cm/x.csv.zip"
HTML = "text/html"
ZIP = ZIP_MAGIC + b"made-up test bytes"  # not a real NSE file (rule 9)


class FakeClock:
    """Monotonic time that only moves when the downloader sleeps."""

    def __init__(self) -> None:
        self.now = 100.0
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def downloader(handler: Callable[[httpx2.Request], httpx2.Response], clock: FakeClock) -> NseDownloader:
    client = httpx2.Client(transport=httpx2.MockTransport(handler), headers={"user-agent": USER_AGENT})
    return NseDownloader(client, sleep=clock.sleep, monotonic=clock.monotonic)


def counting(*responses: httpx2.Response | Exception) -> tuple[Callable[[httpx2.Request], httpx2.Response], list[int]]:
    calls: list[int] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        calls.append(1)
        item = responses[min(len(calls), len(responses)) - 1]
        if isinstance(item, Exception):
            raise item
        return item

    return handler, calls


def test_returns_the_file_bytes_and_identifies_itself() -> None:
    seen: list[str] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request.headers["user-agent"])
        return httpx2.Response(200, content=ZIP)

    assert downloader(handler, FakeClock()).fetch(URL) == ZIP
    assert seen == [USER_AGENT]


def test_a_404_means_nse_has_no_file_and_is_not_retried() -> None:
    handler, calls = counting(httpx2.Response(404))
    with pytest.raises(AppError) as info:
        downloader(handler, FakeClock()).fetch(URL)
    assert info.value.code is ErrorCode.NSE_FILE_MISSING
    assert URL in info.value.detail
    assert len(calls) == 1


def test_a_403_means_nse_refused_us_and_is_not_retried() -> None:
    handler, calls = counting(httpx2.Response(403))
    with pytest.raises(AppError) as info:
        downloader(handler, FakeClock()).fetch(URL)
    assert info.value.code is ErrorCode.NSE_ACCESS_DENIED
    assert len(calls) == 1


def test_a_server_error_is_retried_with_growing_waits_then_succeeds() -> None:
    handler, calls = counting(httpx2.Response(503), httpx2.Response(502), httpx2.Response(200, content=ZIP))
    clock = FakeClock()
    assert downloader(handler, clock).fetch(URL) == ZIP
    assert len(calls) == 3
    backoffs = [s for s in clock.sleeps if s > REQUEST_INTERVAL_S]
    assert backoffs == sorted(backoffs)
    assert len(backoffs) == 2


def test_persistent_server_errors_give_up_as_unavailable() -> None:
    handler, calls = counting(httpx2.Response(503))
    with pytest.raises(AppError) as info:
        downloader(handler, FakeClock()).fetch(URL)
    assert info.value.code is ErrorCode.NSE_UNAVAILABLE
    assert len(calls) == MAX_RETRIES + 1


def test_timeouts_are_retried_then_reported_as_unavailable() -> None:
    handler, calls = counting(httpx2.ReadTimeout("slow"))
    with pytest.raises(AppError) as info:
        downloader(handler, FakeClock()).fetch(URL)
    assert info.value.code is ErrorCode.NSE_UNAVAILABLE
    assert "ReadTimeout" in info.value.detail
    assert len(calls) == MAX_RETRIES + 1


def test_back_to_back_requests_are_spaced_at_least_the_polite_interval() -> None:
    handler, _ = counting(httpx2.Response(200, content=ZIP))
    clock = FakeClock()
    nse = downloader(handler, clock)
    nse.fetch(URL)
    nse.fetch(URL)
    assert clock.sleeps == [REQUEST_INTERVAL_S]


def test_a_download_logs_its_event_with_url_and_size(capsys: pytest.CaptureFixture[str]) -> None:
    handler, _ = counting(httpx2.Response(200, content=ZIP))
    downloader(handler, FakeClock()).fetch(URL)
    out = capsys.readouterr().out
    assert "lake.nse.download.succeeded" in out
    assert URL in out
    assert "durationMs" in out


def test_too_many_requests_is_retried_not_treated_as_a_refusal() -> None:
    handler, calls = counting(httpx2.Response(429), httpx2.Response(200, content=ZIP))
    assert downloader(handler, FakeClock()).fetch(URL) == ZIP
    assert len(calls) == 2


def test_the_real_client_identifies_itself_and_bounds_every_wait() -> None:
    with make_http_client() as client:
        assert client.headers["user-agent"] == USER_AGENT
        assert client.timeout.read == TIMEOUT_S
        assert client.timeout.connect == TIMEOUT_S


def test_a_redirect_loop_is_a_bad_response_and_not_retried() -> None:
    handler, calls = counting(httpx2.TooManyRedirects("loop"))
    with pytest.raises(AppError) as info:
        downloader(handler, FakeClock()).fetch(URL)
    assert info.value.code is ErrorCode.NSE_BAD_RESPONSE
    assert "TooManyRedirects" in info.value.detail
    assert len(calls) == 1


@pytest.mark.parametrize(
    ("response", "hint"),
    [
        (
            httpx2.Response(200, content=b"<html>Access Denied</html>", headers={"content-type": "text/html"}),
            "text/html",
        ),
        (httpx2.Response(200, content=b""), "0 bytes"),
    ],
)
def test_a_200_that_is_not_a_zip_file_is_a_bad_response_not_a_success(response: httpx2.Response, hint: str) -> None:
    handler, calls = counting(response)
    with pytest.raises(AppError) as info:
        downloader(handler, FakeClock()).fetch(URL)
    assert info.value.code is ErrorCode.NSE_BAD_RESPONSE
    assert hint in info.value.detail
    assert len(calls) == 1


@pytest.mark.parametrize("status", [400, 401, 410, 451])
def test_statuses_that_retrying_cannot_fix_fail_at_once(status: int) -> None:
    handler, calls = counting(httpx2.Response(status))
    with pytest.raises(AppError) as info:
        downloader(handler, FakeClock()).fetch(URL)
    assert info.value.code is ErrorCode.NSE_BAD_RESPONSE
    assert f"HTTP {status}" in info.value.detail
    assert len(calls) == 1


def test_giving_up_lists_the_reason_for_every_attempt() -> None:
    handler, _ = counting(httpx2.Response(503), httpx2.Response(429), httpx2.ReadTimeout("slow"), httpx2.Response(502))
    with pytest.raises(AppError) as info:
        downloader(handler, FakeClock()).fetch(URL)
    assert "HTTP 503, HTTP 429, ReadTimeout, HTTP 502" in info.value.detail


def test_a_plain_csv_url_does_not_need_to_be_a_zip_file() -> None:
    handler, _ = counting(httpx2.Response(200, content=b"NAME,OLD,NEW,DATE\n"))
    csv_url = "https://nsearchives.nseindia.com/content/equities/symbolchange.csv"
    assert downloader(handler, FakeClock()).fetch(csv_url) == b"NAME,OLD,NEW,DATE\n"


def test_an_empty_plain_csv_is_still_a_bad_response() -> None:
    handler, _ = counting(httpx2.Response(200, content=b""))
    with pytest.raises(AppError) as info:
        downloader(handler, FakeClock()).fetch("https://nsearchives.nseindia.com/content/equities/symbolchange.csv")
    assert info.value.code is ErrorCode.NSE_BAD_RESPONSE


@pytest.mark.parametrize(
    ("body", "content_type"),
    [(b"<!DOCTYPE html><p>blocked</p>", "text/plain"), (b"NAME,OLD\n", "text/html; charset=utf-8")],
)
def test_a_block_page_for_a_csv_url_is_a_bad_response(body: bytes, content_type: str) -> None:
    handler, _ = counting(httpx2.Response(200, content=body, headers={"content-type": content_type}))
    with pytest.raises(AppError) as info:
        downloader(handler, FakeClock()).fetch("https://nsearchives.nseindia.com/content/equities/symbolchange.csv")
    assert info.value.code is ErrorCode.NSE_BAD_RESPONSE


def test_a_post_sends_json_with_its_headers_and_returns_the_body() -> None:
    seen: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return httpx2.Response(200, content=b'[{"a": 1}]', headers={"content-type": HTML})  # the index site's own label

    data = downloader(handler, FakeClock()).post(URL, {"cinfo": "x"}, {"referer": "https://example.test"})
    assert data == b'[{"a": 1}]'
    assert seen[0].method == "POST"
    assert seen[0].headers["referer"] == "https://example.test"
    assert seen[0].read() in (b'{"cinfo":"x"}', b'{"cinfo": "x"}')


def test_a_post_retries_like_a_download() -> None:
    handler, calls = counting(httpx2.Response(503), httpx2.Response(200, content=b"[]"))
    assert downloader(handler, FakeClock()).post(URL, {}, {}) == b"[]"
    assert len(calls) == 2


@pytest.mark.parametrize("body", [b"", b"  <!DOCTYPE html><html>home page</html>"])
def test_a_web_page_in_place_of_data_is_a_bad_response(body: bytes) -> None:
    handler, _ = counting(httpx2.Response(200, content=body))
    with pytest.raises(AppError) as caught:
        downloader(handler, FakeClock()).post(URL, {}, {})
    assert caught.value.code is ErrorCode.NSE_BAD_RESPONSE
