"""Manual and scheduled generation of persisted tenant weekly reports."""

from __future__ import annotations

import asyncio
import logging
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import func, select

from app.core.config import settings
from app.db.models import MetricSnapshot, Tenant, WeeklyReport
from app.db.session import AsyncSessionLocal

logger = logging.getLogger(__name__)
TEMPLATE_PATH = Path(__file__).parent / "weekly_report.md"


def _display(value: Decimal | float | None, *, percent: bool = False) -> str:
    if value is None:
        return "N/A"
    number = float(value)
    return f"{number:.2%}" if percent else f"{number:.2f}"


async def generate_weekly_report(
    tenant_id: int,
    *,
    period_end: date | None = None,
    trigger_type: str = "manual",
) -> dict[str, Any]:
    """Aggregate seven days of performance and save rendered Markdown."""

    end = period_end or datetime.now(timezone.utc).date()
    start = end - timedelta(days=6)
    async with AsyncSessionLocal() as session:
        tenant = await session.get(Tenant, tenant_id)
        if tenant is None:
            raise ValueError(f"Tenant {tenant_id} does not exist")
        row = (
            await session.execute(
                select(
                    func.count(MetricSnapshot.id),
                    func.avg(MetricSnapshot.cpi),
                    func.avg(MetricSnapshot.cvr),
                    func.avg(MetricSnapshot.roi),
                    func.avg(MetricSnapshot.retention_d1),
                ).where(
                    MetricSnapshot.tenant_id == tenant_id,
                    MetricSnapshot.date >= start,
                    MetricSnapshot.date <= end,
                )
            )
        ).one()
        count, avg_cpi, avg_cvr, avg_roi, avg_retention = row
        summary = {
            "snapshot_count": int(count),
            "avg_cpi": float(avg_cpi) if avg_cpi is not None else None,
            "avg_cvr": float(avg_cvr) if avg_cvr is not None else None,
            "avg_roi": float(avg_roi) if avg_roi is not None else None,
            "avg_retention_d1": float(avg_retention) if avg_retention is not None else None,
        }
        template = TEMPLATE_PATH.read_text(encoding="utf-8")
        markdown = template.format(
            tenant=tenant.name,
            period_start=start.isoformat(),
            period_end=end.isoformat(),
            snapshot_count=summary["snapshot_count"],
            avg_cpi=_display(summary["avg_cpi"]),
            avg_cvr=_display(summary["avg_cvr"], percent=True),
            avg_roi=_display(summary["avg_roi"]),
            avg_retention=_display(summary["avg_retention_d1"], percent=True),
        )
        report = await session.scalar(
            select(WeeklyReport).where(
                WeeklyReport.tenant_id == tenant_id,
                WeeklyReport.period_start == start,
                WeeklyReport.period_end == end,
            )
        )
        if report is None:
            report = WeeklyReport(
                tenant_id=tenant_id,
                period_start=start,
                period_end=end,
                summary=summary,
                content_markdown=markdown,
                trigger_type=trigger_type,
            )
            session.add(report)
        else:
            report.summary = summary
            report.content_markdown = markdown
            report.trigger_type = trigger_type
        await session.commit()
        await session.refresh(report)
        return {
            "id": report.id,
            "tenant_id": tenant_id,
            "period_start": start.isoformat(),
            "period_end": end.isoformat(),
            "summary": summary,
            "content_markdown": markdown,
            "trigger_type": trigger_type,
        }


def _next_scheduled_time(now: datetime) -> datetime:
    days_until = (settings.weekly_report_weekday - now.weekday()) % 7
    candidate_date = now.date() + timedelta(days=days_until)
    candidate = datetime.combine(
        candidate_date,
        time(hour=settings.weekly_report_hour_utc, tzinfo=timezone.utc),
    )
    if candidate <= now:
        candidate += timedelta(days=7)
    return candidate


async def run_scheduled_reports_once() -> None:
    """Create this week's report for every active tenant."""

    async with AsyncSessionLocal() as session:
        tenant_ids = list(
            (await session.scalars(select(Tenant.tenant_id).where(Tenant.is_active.is_(True)))).all()
        )
    for tenant_id in tenant_ids:
        try:
            await generate_weekly_report(tenant_id, trigger_type="scheduled")
        except Exception:
            logger.exception("Scheduled weekly report failed for tenant %s", tenant_id)


async def weekly_report_scheduler() -> None:
    """Wait until the configured UTC weekday/hour, then persist weekly reports."""

    while True:
        now = datetime.now(timezone.utc)
        next_run = _next_scheduled_time(now)
        await asyncio.sleep(max(1.0, (next_run - now).total_seconds()))
        await run_scheduled_reports_once()
