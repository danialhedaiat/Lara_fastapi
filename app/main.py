from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from importlib.metadata import PackageNotFoundError, version

from fastapi import FastAPI

from app.api.routes.health import router as health_router
from app.api.routes.rahkaran import router as rahkaran_router
from app.api.routes.sync import router as sync_router
from app.api.routes.woocommerce import router as woocommerce_router
from app.core.config import settings
from app.core.metrics import MetricsMiddleware, start_metrics_server


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    start_metrics_server()
    yield


# The version lives only in pyproject.toml; read it from the installed package.
try:
    APP_VERSION = version("lara-fastapi")
except PackageNotFoundError:  # running from a checkout without "pip install -e ."
    APP_VERSION = "0.0.0"


app = FastAPI(title=settings.app_name, version=APP_VERSION, lifespan=lifespan)
app.add_middleware(MetricsMiddleware)
app.include_router(health_router)
app.include_router(woocommerce_router)
app.include_router(sync_router)
app.include_router(rahkaran_router)
