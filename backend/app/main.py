"""FastAPI application entry point."""

import asyncio
from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
import hmac
from datetime import datetime, timezone
from sqlalchemy import select

from app.api.attribution import router as attribution_router
from app.api.account import router as account_router
from app.api.briefs import router as briefs_router
from app.api.dashboard import router as dashboard_router
from app.api.reports import router as reports_router
from app.api.routers import router as workflows_router
from app.core.config import settings
from app.integrations.generate_fixtures import seed_demo_fixtures
from app.db.models import WorkflowRun
from app.db.models import TenantApiKey, TenantMembership
from app.db.session import AsyncSessionLocal
from app.core.auth import api_key_digest, read_session
from app.orchestrator.runtime import close_workflow_runtime, initialize_workflow_runtime
from app.reports.weekly import weekly_report_scheduler


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Initialize the persistent LangGraph runtime for the API process."""

    await initialize_workflow_runtime()
    scheduler_task: asyncio.Task[None] | None = None
    try:
        if settings.demo_data_autoseed:
            await seed_demo_fixtures()
        scheduler_task = asyncio.create_task(weekly_report_scheduler())
        yield
    finally:
        if scheduler_task is not None:
            scheduler_task.cancel()
            try:
                await scheduler_task
            except asyncio.CancelledError:
                pass
        await close_workflow_runtime()


app = FastAPI(title="Growth Agent API", version="0.1.0", lifespan=lifespan)


@app.middleware("http")
async def tenant_api_key_guard(request: Request, call_next):
    """Authenticate workspace API keys or signed member sessions on API routes."""
    if not request.url.path.startswith("/api/"):
        return await call_next(request)
    public_paths = {
        "/api/auth/register", "/api/auth/login", "/api/auth/invitations/accept", "/api/account/plans",
    }
    if request.url.path in public_paths:
        return await call_next(request)
    tenant_id = None
    user_id = None
    role = None
    authorization = request.headers.get("authorization", "")
    if authorization.lower().startswith("bearer "):
        session_claims = read_session(authorization[7:].strip())
        if session_claims:
            user_id = session_claims["user_id"]
            tenant_id = session_claims["tenant_id"]
            async with AsyncSessionLocal() as session:
                membership = await session.scalar(select(TenantMembership).where(
                    TenantMembership.user_id == user_id,
                    TenantMembership.tenant_id == tenant_id,
                    TenantMembership.is_active.is_(True),
                ))
                if membership is not None:
                    role = membership.role
                else:
                    tenant_id = None
    provided = request.headers.get("x-api-key", "")
    if tenant_id is None and provided:
        tenant_id = next(
            (key for key, secret in settings.tenant_api_keys.items() if secret and hmac.compare_digest(secret, provided)),
            None,
        )
        if tenant_id is None:
            digest = api_key_digest(provided)
            async with AsyncSessionLocal() as session:
                rows = await session.scalars(select(TenantApiKey).where(
                    TenantApiKey.key_prefix == provided[:16], TenantApiKey.revoked_at.is_(None),
                ))
                for key_record in rows:
                    if hmac.compare_digest(key_record.key_hash, digest):
                        tenant_id = key_record.tenant_id
                        key_record.last_used_at = datetime.now(timezone.utc)
                        await session.commit()
                        break
    if tenant_id is None:
        return JSONResponse({"detail": "需要有效的工作区登录或 API Key"}, status_code=401)
    requested_tenant = request.query_params.get("tenant_id")
    if requested_tenant and requested_tenant.isdigit() and int(requested_tenant) != tenant_id:
        return JSONResponse({"detail": "API key is not authorized for this tenant"}, status_code=403)
    request.state.tenant_id = tenant_id
    request.state.user_id = user_id
    request.state.role = role
    parts = request.url.path.split("/")
    if len(parts) >= 4 and parts[2] == "workflows" and parts[3].isdigit():
        async with AsyncSessionLocal() as session:
            owner = await session.scalar(select(WorkflowRun.tenant_id).where(WorkflowRun.id == int(parts[3])))
        if owner is not None and owner != tenant_id:
            return JSONResponse({"detail": "Workflow not found"}, status_code=404)
    return await call_next(request)

app.include_router(workflows_router)
app.include_router(account_router)
app.include_router(dashboard_router)
app.include_router(attribution_router)
app.include_router(briefs_router)
app.include_router(reports_router)


@app.get("/api/session", tags=["auth"])
async def api_session(request: Request) -> dict[str, int]:
    """Return the tenant identity resolved from the caller's API key."""
    return {"tenant_id": request.state.tenant_id}


@app.get("/healthz", tags=["health"])
async def healthz() -> dict[str, str]:
    """Report that the API process is ready to serve requests."""

    return {"status": "ok"}
