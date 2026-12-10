"""On-demand metric collection and attribution rule execution."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.db.models import Campaign, MetricSnapshot
from app.db.session import AsyncSessionLocal
from app.integrations.base import DateRange
from app.integrations.bi import MockAdapter as BIMockAdapter
from app.integrations.google import MockAdapter as GoogleMockAdapter
from app.integrations.meta import MockAdapter as MetaMockAdapter
from app.integrations.tiktok import MockAdapter as TikTokMockAdapter
from app.skills.attribution import AttributionInput, AttributionSkill, CampaignSpend, MetricInput

router = APIRouter(prefix="/api/attribution", tags=["attribution"])
PLATFORM_ADAPTERS = {"TK": TikTokMockAdapter, "Google": GoogleMockAdapter, "Meta": MetaMockAdapter}


@router.post("/run")
async def run_attribution(
    tenant_id: int = Query(gt=0),
    start_date: date | None = None,
    end_date: date | None = None,
) -> dict[str, Any]:
    """Collect adapter metrics, persist snapshots, and run configured anomaly rules."""

    end = end_date or date.today()
    start = start_date or end - timedelta(days=29)
    if end < start:
        raise HTTPException(status_code=422, detail="end_date must be on or after start_date")
    date_range = DateRange(start_date=start, end_date=end)
    async with AsyncSessionLocal() as session:
        campaigns = list(
            (
                await session.scalars(select(Campaign).where(Campaign.tenant_id == tenant_id, Campaign.status == "active"))
            ).all()
        )
    if not campaigns:
        raise HTTPException(status_code=404, detail="No active campaigns found for tenant")

    rows = []
    by_platform: dict[str, list[Campaign]] = {}
    for campaign in campaigns:
        by_platform.setdefault(campaign.platform, []).append(campaign)
    for platform, platform_campaigns in by_platform.items():
        adapter_type = PLATFORM_ADAPTERS.get(platform)
        if adapter_type is None:
            continue
        adapter_rows = await adapter_type().fetch_metrics([campaign.id for campaign in platform_campaigns], date_range)
        rows.extend(adapter_rows)
    if not rows:
        rows = await BIMockAdapter().fetch_metrics([campaign.id for campaign in campaigns], date_range)

    async with AsyncSessionLocal() as session:
        values = [
            {
                "tenant_id": row.tenant_id,
                "campaign_id": row.campaign_id,
                "creative_id": row.creative_id,
                "date": row.date,
                "cpi": row.cpi,
                "cvr": row.cvr,
                "roi": row.roi,
                "retention_d1": row.retention_d1,
                "spend": row.spend,
            }
            for row in rows
        ]
        if values:
            stmt = insert(MetricSnapshot).values(values)
            stmt = stmt.on_conflict_do_update(
                index_elements=["creative_id", "date"],
                set_={key: getattr(stmt.excluded, key) for key in ("tenant_id", "campaign_id", "cpi", "cvr", "roi", "retention_d1", "spend")},
            )
            await session.execute(stmt)
            await session.commit()

    campaigns_by_id = {campaign.id: campaign for campaign in campaigns}
    platform_for_campaign = {campaign.id: campaign.platform for campaign in campaigns}
    context: list[CampaignSpend] = []
    range_days = (end - start).days + 1
    for campaign in campaigns:
        spend = sum((Decimal(str(row.spend or 0)) for row in rows if row.campaign_id == campaign.id), Decimal("0"))
        target_cpi = (campaign.audience or {}).get("target_cpi")
        period_budget = campaign.budget * Decimal(range_days) / Decimal(30)
        context.append(
            CampaignSpend(
                campaign_id=campaign.id,
                platform=campaign.platform,
                budget=max(period_budget, Decimal("0.01")),
                spend=spend,
                target_cpi=Decimal(str(target_cpi)) if target_cpi is not None else None,
            )
        )
    metric_inputs = [
        MetricInput(
            tenant_id=row.tenant_id,
            campaign_id=row.campaign_id,
            creative_id=row.creative_id,
            platform=platform_for_campaign.get(row.campaign_id, "BI"),
            date=row.date,
            cpi=row.cpi,
            cvr=row.cvr,
            roi=row.roi,
            retention_d1=row.retention_d1,
            spend=row.spend,
        )
        for row in rows
        if row.tenant_id == tenant_id
    ]
    result = await AttributionSkill().run(
        AttributionInput(tenant_id=tenant_id, metrics=metric_inputs, campaigns=context)
    )
    return {
        **result.model_dump(mode="json"),
        "snapshots_collected": len(metric_inputs),
        "campaigns_collected": len(campaigns_by_id),
    }
