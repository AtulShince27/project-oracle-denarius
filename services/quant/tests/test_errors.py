from fastapi import Query
from fastapi.testclient import TestClient

from quant.app import create_app
from quant.config import Settings
from quant.constants.errors import PROBLEM_CONTENT_TYPE


def test_unknown_route_is_a_404_problem(client: TestClient) -> None:
    res = client.get("/nope", headers={"x-request-id": "abc-123"})
    assert res.status_code == 404
    assert res.headers["content-type"].startswith(PROBLEM_CONTENT_TYPE)
    body = res.json()
    assert body["code"] == "ROUTE_NOT_FOUND"
    assert body["type"] == "urn:oracle-denarius:problem:route-not-found"
    assert body["instance"] == "/nope"
    assert body["requestId"] == "abc-123"


def test_wrong_method_is_a_405_problem(client: TestClient) -> None:
    res = client.post("/health")
    assert res.status_code == 405
    assert res.json()["code"] == "METHOD_NOT_ALLOWED"


def _app_with_extra_routes() -> TestClient:
    app = create_app(Settings(env="test", log_json=True))

    @app.get("/boom")
    async def boom() -> None:
        raise RuntimeError("kaboom")

    @app.get("/needs-int")
    async def needs_int(n: int = Query()) -> int:
        return n

    return TestClient(app, raise_server_exceptions=False)


def test_unexpected_exception_is_a_500_without_leaking_internals() -> None:
    res = _app_with_extra_routes().get("/boom")
    assert res.status_code == 500
    assert res.json()["code"] == "INTERNAL"
    assert "kaboom" not in res.text


def test_validation_errors_list_the_bad_fields() -> None:
    res = _app_with_extra_routes().get("/needs-int", params={"n": "x"})
    assert res.status_code == 400
    body = res.json()
    assert body["code"] == "VALIDATION_FAILED"
    assert body["errors"][0]["loc"] == ["query", "n"]
