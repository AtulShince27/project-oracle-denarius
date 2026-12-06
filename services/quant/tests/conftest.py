import pytest
from fastapi.testclient import TestClient

from quant.app import create_app
from quant.config import Settings


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(Settings(env="test", log_json=True)), raise_server_exceptions=False)
