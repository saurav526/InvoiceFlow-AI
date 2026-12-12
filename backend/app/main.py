"""FastAPI application entrypoint."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import (
    analytics,
    auth,
    channels,
    exports,
    invoices,
    purchase_orders,
    vendors,
)
from app.api import settings as settings_api
from app.config import get_settings

app_settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    """Ensure upload and export directories exist on startup."""
    _ = app_settings.upload_path
    _ = app_settings.export_path
    yield


app = FastAPI(
    title=app_settings.app_name,
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=app_settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix=app_settings.api_prefix)
app.include_router(invoices.router, prefix=app_settings.api_prefix)
app.include_router(vendors.router, prefix=app_settings.api_prefix)
app.include_router(purchase_orders.router, prefix=app_settings.api_prefix)
app.include_router(channels.router, prefix=app_settings.api_prefix)
app.include_router(settings_api.router, prefix=app_settings.api_prefix)
app.include_router(analytics.router, prefix=app_settings.api_prefix)
app.include_router(exports.router, prefix=app_settings.api_prefix)


@app.get("/health")
def health_check() -> dict[str, str]:
    """Liveness probe endpoint."""
    return {"status": "ok", "service": app_settings.app_name}
