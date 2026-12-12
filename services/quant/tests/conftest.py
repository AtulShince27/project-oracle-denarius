import pytest
import structlog
from fastapi.testclient import TestClient

from quant.app import create_app
from quant.config import Settings


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(Settings(env="test", log_json=True)), raise_server_exceptions=False)


@pytest.fixture(autouse=True)
def plain_logs() -> None:
    """Every test starts from structlog's plain defaults, whatever an earlier test configured.

    CLI tests call configure_logging, whose coloured console output would otherwise leak into
    later tests and split `key=value` pairs with colour codes.
    """
    structlog.reset_defaults()
    structlog.contextvars.clear_contextvars()
