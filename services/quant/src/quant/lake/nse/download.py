"""A polite NSE archive downloader: paced, bounded, retried, and mapped to the error catalogue."""

import time
from collections.abc import Callable, Mapping
from http import HTTPStatus

import httpx2

from quant.constants.errors import ErrorCode
from quant.constants.log_events import LogEvent, LogField
from quant.errors import AppError
from quant.lake.nse.constants import (
    BACKOFF_BASE_S,
    HTML_CONTENT_TYPE,
    MAX_RETRIES,
    REQUEST_INTERVAL_S,
    RETRYABLE_STATUSES,
    TIMEOUT_S,
    USER_AGENT,
    ZIP_MAGIC,
    ZIP_SUFFIX,
)
from quant.logs import get_logger
from quant.timing import timed

KNOWN_REFUSALS = {HTTPStatus.NOT_FOUND: ErrorCode.NSE_FILE_MISSING, HTTPStatus.FORBIDDEN: ErrorCode.NSE_ACCESS_DENIED}


class _RetryableError(Exception):
    """A failure worth another try: a 429, a 5xx, a timeout or a dropped connection."""


def _app_error(code: ErrorCode, what: str, url: str) -> AppError:
    return AppError(code, f"{AppError(code).detail} ({what} on {url})")


def require_zip(data: bytes, url: str, content_type: str = "unknown type") -> None:
    """Refuse anything that is not a zip file: a block page or an empty body is not a download."""
    if not data.startswith(ZIP_MAGIC):
        raise _app_error(ErrorCode.NSE_BAD_RESPONSE, f"{len(data)} bytes of {content_type}, not a zip file", url)


def require_csv(data: bytes, url: str, content_type: str) -> None:
    """Refuse an empty body or a web page served in place of a CSV file (a block or error page)."""
    if not data or content_type.lower().startswith(HTML_CONTENT_TYPE) or data.lstrip().startswith(b"<"):
        raise _app_error(ErrorCode.NSE_BAD_RESPONSE, f"{len(data)} bytes of {content_type}, not a CSV file", url)


def require_data(data: bytes, url: str, content_type: str) -> None:
    """Refuse an empty body or a web page. The index site labels its JSON text/html, so only the body counts."""
    if not data or data.lstrip().startswith(b"<"):
        raise _app_error(ErrorCode.NSE_BAD_RESPONSE, f"{len(data)} bytes of {content_type}, not data", url)


Require = Callable[[bytes, str, str], None]


def make_http_client() -> httpx2.Client:
    return httpx2.Client(headers={"user-agent": USER_AGENT}, timeout=httpx2.Timeout(TIMEOUT_S), follow_redirects=True)


class NseDownloader:
    def __init__(
        self,
        client: httpx2.Client,
        *,
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._client = client
        self._sleep = sleep
        self._monotonic = monotonic
        self._last_request: float | None = None

    def fetch(self, url: str) -> bytes:
        """Download `url`: a zip file if the URL ends in .zip, otherwise a CSV file.

        Raises NSE_FILE_MISSING (404), NSE_ACCESS_DENIED (403), NSE_BAD_RESPONSE (anything
        retrying cannot fix) or NSE_UNAVAILABLE (still failing after every retry).
        """
        require = require_zip if url.endswith(ZIP_SUFFIX) else require_csv
        return self._with_retries(url, lambda: self._client.get(url), require)

    def post(self, url: str, payload: object, headers: Mapping[str, str]) -> bytes:
        """Send `payload` as JSON and return the data that comes back; fails like `fetch`."""
        return self._with_retries(url, lambda: self._client.post(url, json=payload, headers=headers), require_data)

    def _with_retries(self, url: str, send: Callable[[], httpx2.Response], require: Require) -> bytes:
        reasons: list[str] = []
        for attempt in range(MAX_RETRIES + 1):
            if attempt:
                self._back_off(url, attempt, reasons[-1])
            try:
                return self._once(url, send, require)
            except _RetryableError as err:
                reasons.append(str(err))
        raise _app_error(ErrorCode.NSE_UNAVAILABLE, ", ".join(reasons), url)

    def _once(self, url: str, send: Callable[[], httpx2.Response], require: Require) -> bytes:
        self._pace()
        try:
            with timed(LogEvent.NSE_DOWNLOAD_SUCCEEDED, f"Downloaded {url}", **{LogField.URL: url}):
                response = send()
                self._check(response, url, require)
        except httpx2.TransportError as err:  # timeouts, refused or dropped connections
            raise _RetryableError(type(err).__name__) from err
        except httpx2.HTTPError as err:  # redirect loops, undecodable bodies: retrying will not help
            raise _app_error(ErrorCode.NSE_BAD_RESPONSE, type(err).__name__, url) from err
        return response.content

    def _check(self, response: httpx2.Response, url: str, require: Require) -> None:
        status = response.status_code
        if status in KNOWN_REFUSALS:
            raise _app_error(KNOWN_REFUSALS[HTTPStatus(status)], f"HTTP {status}", url)
        if status in RETRYABLE_STATUSES:
            raise _RetryableError(f"HTTP {status}")
        if status != HTTPStatus.OK:
            raise _app_error(ErrorCode.NSE_BAD_RESPONSE, f"HTTP {status}", url)
        require(response.content, url, response.headers.get("content-type", "unknown type"))

    def _pace(self) -> None:
        now = self._monotonic()
        if self._last_request is not None:
            wait = REQUEST_INTERVAL_S - (now - self._last_request)
            if wait > 0:
                self._sleep(wait)
        self._last_request = self._monotonic()

    def _back_off(self, url: str, attempt: int, reason: str) -> None:
        wait = BACKOFF_BASE_S**attempt
        get_logger().warning(
            LogEvent.NSE_DOWNLOAD_RETRYING,
            msg=f"Retrying {url} in {wait:g}s after {reason}",
            **{LogField.URL: url, LogField.ATTEMPT: attempt, LogField.REASON: reason},
        )
        self._sleep(wait)
