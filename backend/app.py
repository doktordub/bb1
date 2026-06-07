from __future__ import annotations

from collections.abc import Callable
from contextlib import asynccontextmanager
import logging
from pathlib import Path

from fastapi import FastAPI

from backend.configuration import AppConfig
from backend.configuration import default_config_path, load_config
from backend.container import AppContainer, build_container
from backend.observability import build_log_context, configure_logging, emit_log
from backend.routes.capabilities import router as capabilities_router
from backend.routes.chat import router as chat_router
from backend.routes.context import router as context_router
from backend.routes.status import router as status_router
from backend.routes.stream import router as stream_router

logger = logging.getLogger(__name__)

ContainerFactory = Callable[[AppConfig, Path], AppContainer]


@asynccontextmanager
async def lifespan(application: FastAPI, container_factory: ContainerFactory):
    config_path = default_config_path()
    configuration = load_config(config_path)
    configure_logging(configuration)
    application.state.container = container_factory(configuration, config_path)
    await application.state.container.initialize_mcp()
    emit_log(
        logger,
        logging.INFO,
        "Backend startup completed.",
        **build_log_context(
            configuration,
            route="lifespan",
            llm_state=application.state.container.status.llm.state.value,
            mcp_state=application.state.container.status.mcp.state.value,
            config_path=str(config_path),
        ),
    )

    try:
        yield
    finally:
        container = getattr(application.state, "container", None)
        if container is not None:
            emit_log(
                logger,
                logging.INFO,
                "Backend shutdown started.",
                **container.log_context(route="lifespan"),
            )
            await container.aclose()
        application.state.container = None


def create_app(*, container_factory: ContainerFactory = build_container) -> FastAPI:
    application = FastAPI(
        title="BB1 Backend",
        version="0.1.0",
        lifespan=lambda app: lifespan(app, container_factory),
    )
    application.include_router(status_router)
    application.include_router(capabilities_router)
    application.include_router(context_router)
    application.include_router(chat_router)
    application.include_router(stream_router)
    return application


app = create_app()
