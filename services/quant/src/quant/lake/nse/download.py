"""A polite NSE archive downloader: paced, bounded, retried, and mapped to the error catalogue."""

import time
from collections.abc import Callable
from http import HTTPStatus

import httpx2

from quant.constants.errors import ErrorCode
from quant.constants.log_events import LogEvent, LogField
from quant.errors import AppError
from quant.lake.nse.constants import BACKOFF_BASE_S, MAX_RETRIES, REQUEST_INTERVAL_S, TIMEOUT_S, USER_AGENT
from quant.logs import get_logger
from quant.timing import timed

NO_RETRY = {HTTPStatus.NOT_FOUND: ErrorCode.NSE_FILE_MISSING, HTTPStatus.FORBIDDEN: ErrorCode.NSE_ACCESS_DENIED}


class _RetryableError(Exception):
    """A failure worth another try: a 5xx, a 429, a timeout or a dropped connection."""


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
        """Download `url`. Raises NSE_FILE_MISSING, NSE_ACCESS_DENIED or NSE_UNAVAILABLE."""
        reason = ""
        for attempt in range(MAX_RETRIES + 1):
            if attempt:
                self._back_off(url, attempt, reason)
            try:
                return self._once(url)
            except _RetryableError as err:
                reason = str(err)
        detail = f"{AppError(ErrorCode.NSE_UNAVAILABLE).detail} ({reason} on {url})"
        raise AppError(ErrorCode.NSE_UNAVAILABLE, detail)

    def _once(self, url: str) -> bytes:
        self._pace()
        try:
            with timed(LogEvent.NSE_DOWNLOAD_SUCCEEDED, f"Downloaded {url}", **{LogField.URL: url}):
                response = self._client.get(url)
                self._raise_for(response, url)
        except httpx2.TransportError as err:  # timeouts, refused or dropped connections
            raise _RetryableError(type(err).__name__) from err
        return response.content

    def _raise_for(self, response: httpx2.Response, url: str) -> None:
        if response.status_code in NO_RETRY:
            code = NO_RETRY[HTTPStatus(response.status_code)]
            raise AppError(code, f"{AppError(code).detail} (HTTP {response.status_code} on {url})")
        if response.status_code != HTTPStatus.OK:  # 5xx, 429 rate limits and anything else unexpected
            raise _RetryableError(f"HTTP {response.status_code}")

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
