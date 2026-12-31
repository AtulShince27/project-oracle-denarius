"""FastAPI application factory."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI

from quant.config import Settings, get_settings
from quant.constants.log_events import LogEvent
from quant.errors import install_error_handlers
from quant.lake.copy_timer import keep_fresh
from quant.lake.local_copy import LakeCopy
from quant.logs import configure_logging, get_logger
from quant.middleware import request_context
from quant.routes import health, prices


def create_app(settings: Settings | None = None, copy: LakeCopy | None = None) -> FastAPI:
    """The service; with a `copy` of the lake it is refreshed at start-up and on a timer, never delaying a request."""
    cfg = settings or get_settings()
    configure_logging(cfg.log_level, json=cfg.log_json)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        get_logger().info(LogEvent.APP_STARTED, msg=f"Quant service listening on :{cfg.port}", env=cfg.env)
        timer = asyncio.create_task(keep_fresh(copy)) if copy else None
        try:
            yield
        finally:
            if copy and timer:
                copy.stop()  # a thread cannot be cancelled: without this the exit would wait for the whole download
                timer.cancel()
                with suppress(asyncio.CancelledError):
                    await timer
            # Runs even when shutdown is interrupted, so the log always shows the stop.
            get_logger().info(LogEvent.APP_STOPPING, msg="Quant service stopping")

    app = FastAPI(title="Oracle Denarius quant", lifespan=lifespan)
    app.state.lake_copy = copy
    app.middleware("http")(request_context)
    install_error_handlers(app)
    app.include_router(health.router)
    app.include_router(prices.router)
    return app
