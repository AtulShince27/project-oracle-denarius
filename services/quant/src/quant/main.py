"""Entry point: `uv run quant` or `python -m quant.main`."""

import uvicorn

from quant.app import create_app
from quant.config import get_settings

LOOPBACK = "127.0.0.1"


def run() -> None:
    settings = get_settings()
    uvicorn.run(create_app(settings), host=LOOPBACK, port=settings.port, access_log=False)


if __name__ == "__main__":
    run()
