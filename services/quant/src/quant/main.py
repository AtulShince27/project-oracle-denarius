"""Entry point: `uv run quant` or `python -m quant.main`."""

import uvicorn

from quant.app import create_app
from quant.config import get_settings
from quant.lake.copy_timer import open_copy
from quant.logs import configure_logging

LOOPBACK = "127.0.0.1"


def run() -> None:
    settings = get_settings()
    configure_logging(settings.log_level, json=settings.log_json)  # before the copy opens, which logs
    app = create_app(settings, open_copy(settings.lake_copy_dir))
    uvicorn.run(app, host=LOOPBACK, port=settings.port, access_log=False)


if __name__ == "__main__":
    run()
