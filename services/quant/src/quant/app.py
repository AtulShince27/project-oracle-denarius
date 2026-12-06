"""FastAPI application factory."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from quant.config import Settings, get_settings
from quant.constants.log_events import LogEvent
from quant.errors import install_error_handlers
from quant.logs import configure_logging, get_logger
from quant.middleware import request_context
from quant.routes import health


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()
    configure_logging(cfg.log_level, json=cfg.log_json)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        get_logger().info(LogEvent.APP_STARTED, msg=f"Quant service listening on :{cfg.port}", env=cfg.env)
        try:
            yield
        finally:
            # Runs even when shutdown is interrupted, so the log always shows the stop.
            get_logger().info(LogEvent.APP_STOPPING, msg="Quant service stopping")

    app = FastAPI(title="Oracle Denarius quant", lifespan=lifespan)
    app.middleware("http")(request_context)
    install_error_handlers(app)
    app.include_router(health.router)
    return app
