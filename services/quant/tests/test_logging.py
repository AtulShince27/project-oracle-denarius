import json

import pytest
from fastapi.testclient import TestClient

from quant.middleware import request_id_from


def _events(out: str) -> list[dict[str, object]]:
    return [json.loads(line) for line in out.splitlines() if line.startswith("{")]


def test_each_request_logs_one_completion_line_with_shared_field_names(
    client: TestClient, capsys: pytest.CaptureFixture[str]
) -> None:
    client.get("/health", headers={"x-request-id": "req-1"})
    done = [e for e in _events(capsys.readouterr().out) if e["event"] == "http.request.completed"]
    assert len(done) == 1
    line = done[0]
    assert line["reqId"] == "req-1"
    assert line["status"] == 200
    assert line["service"] == "quant"
    assert isinstance(line["durationMs"], float)
    assert line["msg"] == "GET /health 200"


def test_rejections_log_the_error_code_and_a_numeric_status(
    client: TestClient, capsys: pytest.CaptureFixture[str]
) -> None:
    client.get("/nope")
    events = _events(capsys.readouterr().out)
    rejected = next(e for e in events if e["event"] == "http.request.rejected")
    done = next(e for e in events if e["event"] == "http.request.completed")
    assert rejected["code"] == "ROUTE_NOT_FOUND"
    assert rejected["level"] == "warning"
    assert done["status"] == 404


@pytest.mark.parametrize("header", [None, "", "has space", "x" * 200, "<script>"])
def test_unsafe_or_missing_request_ids_are_replaced(header: str | None) -> None:
    minted = request_id_from(header)
    assert minted != header
    assert len(minted) == 36


def test_start_and_stop_are_logged(capsys: pytest.CaptureFixture[str]) -> None:
    from quant.app import create_app
    from quant.config import Settings

    with TestClient(create_app(Settings(env="test", log_json=True))):
        pass
    names = [e["event"] for e in _events(capsys.readouterr().out)]
    assert names == ["app.started", "app.stopping"]


def test_stop_is_logged_even_when_the_app_exits_with_an_error(capsys: pytest.CaptureFixture[str]) -> None:
    import asyncio

    from quant.app import create_app
    from quant.config import Settings

    app = create_app(Settings(env="test", log_json=True))

    async def crash_while_serving() -> None:
        async with app.router.lifespan_context(app):
            raise RuntimeError("crash while serving")

    with pytest.raises(RuntimeError):
        asyncio.run(crash_while_serving())
    names = [e["event"] for e in _events(capsys.readouterr().out)]
    assert names == ["app.started", "app.stopping"]
