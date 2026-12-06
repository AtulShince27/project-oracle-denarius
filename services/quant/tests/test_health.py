from fastapi.testclient import TestClient


def test_health_reports_ok(client: TestClient) -> None:
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "service": "quant"}
    assert res.headers["x-request-id"]
