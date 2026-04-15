from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import api_router
from app.utils.config import get_settings
from app.utils.logging import configure_logging, get_logger


@asynccontextmanager
async def lifespan(_: FastAPI):
    configure_logging()
    logger = get_logger(__name__)
    settings = get_settings()
    logger.info("Starting service", extra={"app_name": settings.app_name})
    yield
    logger.info("Shutting down service", extra={"app_name": settings.app_name})


def create_app() -> FastAPI:
    settings = get_settings()
    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        lifespan=lifespan,
    )
    application.include_router(api_router, prefix="/api")
    return application


app = create_app()
