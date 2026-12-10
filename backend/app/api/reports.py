"""Manual and scheduled weekly report API."""

from datetime import date
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select

from app.db.models import WeeklyReport
from app.db.session import AsyncSessionLocal
from app.reports.weekly import generate_weekly_report

router = APIRouter(prefix="/api/reports", tags=["reports"])


@router.post("/weekly")
async def create_weekly_report(
    tenant_id: int = Query(gt=0),
    period_end: date | None = None,
) -> dict[str, Any]:
    """Manually generate and persist a tenant's latest seven-day Markdown report."""

    try:
        return await generate_weekly_report(tenant_id, period_end=period_end, trigger_type="manual")
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/weekly/latest")
async def latest_weekly_report(tenant_id: int = Query(gt=0)) -> dict[str, Any]:
    """Return the most recently generated tenant report."""

    async with AsyncSessionLocal() as session:
        report = await session.scalar(
            select(WeeklyReport)
            .where(WeeklyReport.tenant_id == tenant_id)
            .order_by(WeeklyReport.period_end.desc())
            .limit(1)
        )
    if report is None:
        raise HTTPException(status_code=404, detail="No weekly report found")
    return {
        "id": report.id,
        "tenant_id": report.tenant_id,
        "period_start": report.period_start.isoformat(),
        "period_end": report.period_end.isoformat(),
        "summary": report.summary,
        "content_markdown": report.content_markdown,
        "trigger_type": report.trigger_type,
    }
