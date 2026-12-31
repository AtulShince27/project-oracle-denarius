"""The local copy is refreshed at start-up and on a timer, and nothing it meets stops the service."""

import asyncio
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from quant.app import create_app
from quant.config import Settings
from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake.copy_timer import keep_fresh, open_copy
from quant.lake.local_copy import LakeCopy, Refresh
from quant.lake.settings import LakeSettings

SOON = 0.001


class Stub:
    """Stands in for a LakeCopy: each refresh plays the next step, then the timer's task is cancelled."""

    def __init__(self, *steps: Refresh | Exception) -> None:
        self.steps = list(steps)
        self.calls = 0

    def refresh(self) -> Refresh:
        self.calls += 1
        step = self.steps.pop(0) if self.steps else Refresh.UNCHANGED
        if isinstance(step, Exception):
            raise step
        return step


def play(stub: Stub) -> None:
    async def until_done() -> None:
        task = asyncio.create_task(keep_fresh(stub, every=SOON))
        while stub.steps:
            await asyncio.sleep(SOON)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(asyncio.wait_for(until_done(), timeout=5))


def test_it_refreshes_at_once_and_then_again() -> None:
    stub = Stub(Refresh.UPDATED, Refresh.UNCHANGED, Refresh.WAITING)
    play(stub)
    assert stub.calls >= 3


def test_a_lake_error_is_logged_with_its_code_and_tried_again(capsys: pytest.CaptureFixture[str]) -> None:
    stub = Stub(AppError(ErrorCode.LAKE_UNAVAILABLE), Refresh.UPDATED)
    play(stub)
    out = capsys.readouterr().out
    assert stub.calls >= 2
    assert "lake.copy.refresh.failed" in out
    assert "LAKE_UNAVAILABLE" in out


def test_an_unexpected_error_does_not_stop_the_timer(capsys: pytest.CaptureFixture[str]) -> None:
    stub = Stub(OSError("disk full"), Refresh.UPDATED)
    play(stub)
    out = capsys.readouterr().out
    assert stub.calls >= 2
    assert "INTERNAL" in out
    assert "disk full" in out


def test_without_keys_there_is_no_copy_and_the_log_says_why(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert (
        open_copy(tmp_path, LakeSettings(_env_file=None, r2_account_id="", r2_bucket="", r2_read_access_key_id=""))
        is None
    )
    out = capsys.readouterr().out
    assert "lake.copy.disabled" in out
    assert "R2_ACCOUNT_ID" in out


def test_with_keys_the_copy_opens_with_the_read_key_only(tmp_path: Path) -> None:
    settings = LakeSettings(
        _env_file=None,
        r2_account_id="acc",
        r2_bucket="b",
        r2_read_access_key_id="read-id",
        r2_read_secret_access_key=SecretStr("read-secret"),
        r2_access_key_id="",
        r2_secret_access_key=SecretStr(""),
    )
    assert isinstance(open_copy(tmp_path / "lake", settings), LakeCopy)


def test_the_service_refreshes_while_it_runs_and_stops_cleanly() -> None:
    stub = Stub(*[Refresh.UNCHANGED] * 3)
    app = create_app(Settings(env="test", log_json=True), copy=stub)  # type: ignore[arg-type]
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert app.state.lake_copy is stub
    assert stub.calls == 1
