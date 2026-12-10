"""Aggregate pilot, metric trend, badcase, and OKR dashboard endpoints."""

from __future__ import annotations

import importlib.util
from datetime import date, timedelta
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import func, select

from app.core.config import settings
from app.db.models import (
    BadCase,
    Creator,
    MetricSnapshot,
    ReviewRecord,
    Tenant,
    WorkflowRun,
)
from app.db.session import AsyncSessionLocal

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])
REQUIRED_SKILLS = ("material_generate", "ab_test_planner", "attribution", "creator_review", "settlement")


@router.get("/tenants")
async def dashboard_tenants(request: Request) -> dict[str, Any]:
    """List active tenants with available metric snapshot counts for selectors."""

    async with AsyncSessionLocal() as session:
        rows = (
            await session.execute(
                select(
                    Tenant.tenant_id,
                    Tenant.name,
                    Tenant.plan_type,
                    func.count(MetricSnapshot.id),
                )
                .outerjoin(MetricSnapshot, MetricSnapshot.tenant_id == Tenant.tenant_id)
                .where(Tenant.is_active.is_(True), Tenant.tenant_id == request.state.tenant_id)
                .group_by(Tenant.tenant_id, Tenant.name, Tenant.plan_type)
                .order_by(Tenant.tenant_id)
            )
        ).all()
    return {
        "tenants": [
            {
                "tenant_id": row[0],
                "name": row[1],
                "plan_type": row[2],
                "metric_snapshot_count": int(row[3]),
            }
            for row in rows
        ]
    }


def _date_range(value: str | None) -> tuple[date, date]:
    if value is None or value == "last_30_days":
        end = date.today()
        return end - timedelta(days=29), end
    if value in {"last_7_days", "last_90_days"}:
        days = 7 if value == "last_7_days" else 90
        end = date.today()
        return end - timedelta(days=days - 1), end
    parts = value.replace("/", ",").replace(":", ",").split(",")
    if len(parts) != 2:
        raise HTTPException(status_code=422, detail="date_range must be last_N_days or start_date,end_date")
    try:
        start, end = date.fromisoformat(parts[0].strip()), date.fromisoformat(parts[1].strip())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="date_range dates must use YYYY-MM-DD") from exc
    if end < start:
        raise HTTPException(status_code=422, detail="date_range end must be on or after start")
    return start, end


@router.get("/overview")
async def dashboard_overview(request: Request) -> dict[str, Any]:
    """Return pilot count, installed Skill availability, and human adoption."""

    async with AsyncSessionLocal() as session:
        pilot_count = await session.scalar(
            select(func.count(Tenant.tenant_id)).where(Tenant.is_active.is_(True), Tenant.tenant_id == request.state.tenant_id, Tenant.plan_type == "trial")
        )
        review_count, approved_count = (
            await session.execute(
                select(
                    func.count(ReviewRecord.id),
                    func.count(ReviewRecord.id).filter(ReviewRecord.conclusion == "approved"),
                ).where(ReviewRecord.tenant_id == request.state.tenant_id)
            )
        ).one()
        skill_status = {
            name: importlib.util.find_spec(f"app.skills.{name}") is not None for name in REQUIRED_SKILLS
        }
    available_count = sum(skill_status.values())
    return {
        "pilot_customer_count": int(pilot_count or 0),
        "skill_availability_rate": available_count / len(REQUIRED_SKILLS),
        "skills_available": available_count,
        "skills_required": len(REQUIRED_SKILLS),
        "human_adoption_rate": int(approved_count or 0) / int(review_count or 1),
        "review_count": int(review_count or 0),
        "skill_status": skill_status,
    }


@router.get("/metrics")
async def dashboard_metrics(
    tenant_id: int = Query(gt=0),
    date_range: str | None = Query(default="last_30_days"),
) -> dict[str, Any]:
    """Return daily CPI, CVR, ROI, and D1 retention averages for a tenant."""

    start, end = _date_range(date_range)
    async with AsyncSessionLocal() as session:
        rows = (
            await session.execute(
                select(
                    MetricSnapshot.date,
                    func.avg(MetricSnapshot.cpi),
                    func.avg(MetricSnapshot.cvr),
                    func.avg(MetricSnapshot.roi),
                    func.avg(MetricSnapshot.retention_d1),
                    func.count(MetricSnapshot.id),
                )
                .where(
                    MetricSnapshot.tenant_id == tenant_id,
                    MetricSnapshot.date >= start,
                    MetricSnapshot.date <= end,
                )
                .group_by(MetricSnapshot.date)
                .order_by(MetricSnapshot.date)
            )
        ).all()
    return {
        "tenant_id": tenant_id,
        "date_range": {"start_date": start.isoformat(), "end_date": end.isoformat()},
        "trend": [
            {
                "date": row[0].isoformat(),
                "cpi": float(row[1]) if row[1] is not None else None,
                "cvr": float(row[2]) if row[2] is not None else None,
                "roi": float(row[3]) if row[3] is not None else None,
                "retention_d1": float(row[4]) if row[4] is not None else None,
                "snapshot_count": int(row[5]),
            }
            for row in rows
        ],
    }


@router.get("/badcases")
async def dashboard_badcases(
    request: Request,
    tenant_id: int | None = Query(default=None, gt=0),
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    """List reproducibility records, optionally scoped to one tenant."""

    statement = select(BadCase).where(BadCase.tenant_id == request.state.tenant_id).order_by(BadCase.created_at.desc()).limit(limit)
    async with AsyncSessionLocal() as session:
        cases = (await session.scalars(statement)).all()
    return {
        "badcases": [
            {
                "id": case.id,
                "tenant_id": case.tenant_id,
                "skill_name": case.skill_name,
                "error_type": case.error_type,
                "raw_input": case.raw_input,
                "expected_output": case.expected_output,
                "reproduction_status": case.reproduction_status,
                "created_at": case.created_at.isoformat() if case.created_at else None,
            }
            for case in cases
        ]
    }


@router.get("/creators")
async def dashboard_creators(
    request: Request,
    tenant_id: int = Query(gt=0),
    tier: str | None = None,
    platform: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    """List tenant creators with only fields stored in the creator profile."""

    statement = (
        select(Creator)
        .where(Creator.tenant_id == request.state.tenant_id)
        .order_by(Creator.historical_score.desc().nullslast(), Creator.id)
        .limit(limit)
    )
    if tier:
        statement = statement.where(Creator.tier == tier)
    if platform:
        statement = statement.where(Creator.platform == platform)
    async with AsyncSessionLocal() as session:
        creators = (await session.scalars(statement)).all()
    return {
        "creators": [
            {
                "id": creator.id,
                "handle": creator.platform_creator_id or f"creator-{creator.id}",
                "platform": creator.platform,
                "followers": creator.follower_count,
                "tier": creator.tier,
                "language": creator.language,
                "market": None,
                "score": float(creator.historical_score) if creator.historical_score is not None else None,
                "status": "待完善",
                "engagement": None,
            }
            for creator in creators
        ]
    }


@router.get("/okr")
async def dashboard_okr(request: Request) -> dict[str, Any]:
    """Return progress for closure efficiency, growth, creator ecosystem, and monetization."""

    async with AsyncSessionLocal() as session:
        workflow_total, workflow_completed = (
            await session.execute(
                select(
                    func.count(WorkflowRun.id),
                    func.count(WorkflowRun.id).filter(WorkflowRun.status == "completed"),
                ).where(WorkflowRun.tenant_id == request.state.tenant_id)
            )
        ).one()
        metric_roi = await session.scalar(select(func.avg(MetricSnapshot.roi)).where(MetricSnapshot.tenant_id == request.state.tenant_id))
        creator_count = int(await session.scalar(select(func.count(Creator.id)).where(Creator.tenant_id == request.state.tenant_id)) or 0)
        tenant_total, paid_total = (
            await session.execute(
                select(
                    func.count(Tenant.tenant_id),
                    func.count(Tenant.tenant_id).filter(Tenant.plan_type == "paid"),
                ).where(Tenant.tenant_id == request.state.tenant_id)
            )
        ).one()
    loop_rate = float(workflow_completed or 0) / max(int(workflow_total or 0), 1)
    roi = float(metric_roi or 0)
    paid_rate = int(paid_total or 0) / max(int(tenant_total or 0), 1)
    goals = [
        {
            "key": "closed_loop_efficiency",
            "name": "闭环效率",
            "current": loop_rate,
            "target": settings.dashboard_closed_loop_target,
        },
        {
            "key": "growth_effect",
            "name": "增长效果",
            "current": roi,
            "target": settings.dashboard_growth_roi_target,
        },
        {
            "key": "creator_ecosystem",
            "name": "创作者生态",
            "current": creator_count,
            "target": settings.dashboard_creator_target,
        },
        {
            "key": "monetization_conversion",
            "name": "商业化转化",
            "current": paid_rate,
            "target": settings.dashboard_paid_conversion_target,
        },
    ]
    for goal in goals:
        goal["progress"] = min(float(goal["current"]) / max(float(goal["target"]), 1e-9), 1.0)
    return {"okrs": goals}
