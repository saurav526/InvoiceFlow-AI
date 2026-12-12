"""FastAPI application entrypoint."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from app.api import (
    admin,
    analytics,
    auth,
    billing,
    channels,
    compliance,
    copilot,
    exports,
    integrations,
    invoices,
    payments,
    purchase_orders,
    reports,
    vendors,
    workflows,
)
from app.api import settings as settings_api
from app.api.deps import require_roles
from app.config import get_settings
from app.database import get_db
from app.models.user import User, UserRole
from app.security.headers import SecurityHeadersMiddleware
from app.security.rate_limit import RateLimitMiddleware
from app.services.audit import verify_audit_chain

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

app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RateLimitMiddleware)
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
app.include_router(billing.router, prefix=app_settings.api_prefix)
app.include_router(admin.router, prefix=app_settings.api_prefix)
app.include_router(analytics.router, prefix=app_settings.api_prefix)
app.include_router(exports.router, prefix=app_settings.api_prefix)
app.include_router(integrations.router, prefix=app_settings.api_prefix)
app.include_router(compliance.router, prefix=app_settings.api_prefix)
app.include_router(workflows.router, prefix=app_settings.api_prefix)
app.include_router(payments.router, prefix=app_settings.api_prefix)
app.include_router(copilot.router, prefix=app_settings.api_prefix)
app.include_router(reports.router, prefix=app_settings.api_prefix)


@app.get("/health")
def health_check() -> dict[str, str]:
    """Liveness probe endpoint."""
    return {"status": "ok", "service": app_settings.app_name}


@app.get("/api/audit-logs/verify")
def verify_audit_logs(
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
) -> dict[str, object]:
    """Verify hash-chain integrity of all audit log entries."""
    ok, count_or_id, message = verify_audit_chain(db)
    return {"valid": ok, "checked_or_failed_id": count_or_id, "message": message}
