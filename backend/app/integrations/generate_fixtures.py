"""Generate repeatable pilot demo metrics and seed them into PostgreSQL."""

from __future__ import annotations

import asyncio
import json
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.db.models import BadCase, Campaign, Creative, MetricSnapshot, ReviewRecord, Tenant
from app.db.session import AsyncSessionLocal

PLATFORMS = (("TK", "tiktok"), ("Google", "google"), ("Meta", "meta"))
TENANT_COUNT = 3
CREATIVES_PER_CAMPAIGN = 3
DAYS = 30
FIXTURE_DIR = Path(__file__).parent / "fixtures"


def _metric_row(
    *, tenant_id: int, campaign_id: int, creative_id: int, tenant_index: int,
    platform_index: int, creative_index: int, day_index: int, metric_date: date,
) -> dict[str, Any]:
    decaying = creative_index == 2
    roi = (
        Decimal("2.40") - Decimal(max(0, day_index - 25)) * Decimal("0.15")
        if decaying
        else (
        Decimal("1.65") + Decimal(creative_index) * Decimal("0.22") + Decimal(day_index % 5) * Decimal("0.015")
        )
    )
    cpi = Decimal("4.10") if decaying else (
        Decimal("1.80") + Decimal(tenant_index) * Decimal("0.19") + Decimal(platform_index) * Decimal("0.11")
    )
    spend = Decimal(78 + tenant_index * 7 + platform_index * 5 + creative_index * 4 + (day_index % 7) * 3)
    return {
        "tenant_id": tenant_id,
        "campaign_id": campaign_id,
        "creative_id": creative_id,
        "date": metric_date.isoformat(),
        "cpi": float(cpi.quantize(Decimal("0.0001"))),
        "cvr": float((Decimal("0.026") + Decimal(creative_index) * Decimal("0.003")).quantize(Decimal("0.00001"))),
        "roi": float(roi.quantize(Decimal("0.00001"))),
        "retention_d1": float((Decimal("0.21") + Decimal(tenant_index) * Decimal("0.02") + Decimal(creative_index) * Decimal("0.01")).quantize(Decimal("0.00001"))),
        "spend": float(spend.quantize(Decimal("0.01"))),
    }


async def seed_demo_fixtures(*, as_of: date | None = None) -> dict[str, Any]:
    """Upsert 3 tenants × 30 days × 3 platforms × 3 creatives of mock data."""

    end_date = as_of or date.today()
    start_date = end_date - timedelta(days=DAYS - 1)
    fixture_rows: dict[str, list[dict[str, Any]]] = {fixture_name: [] for _, fixture_name in PLATFORMS}
    fixture_rows["bi"] = []

    async with AsyncSessionLocal() as session:
        for tenant_index in range(TENANT_COUNT):
            tenant_name = f"Demo Pilot {tenant_index + 1}"
            tenant = await session.scalar(select(Tenant).where(Tenant.name == tenant_name))
            if tenant is None:
                tenant = Tenant(name=tenant_name, plan_type="trial", is_active=True)
                session.add(tenant)
                await session.flush()

            for platform_index, (platform, fixture_name) in enumerate(PLATFORMS):
                campaign_name = f"{tenant_name} {platform} demo campaign"
                campaign = await session.scalar(
                    select(Campaign).where(Campaign.tenant_id == tenant.tenant_id, Campaign.name == campaign_name)
                )
                if campaign is None:
                    campaign = Campaign(
                        tenant_id=tenant.tenant_id,
                        name=campaign_name,
                        platform=platform,
                        budget=Decimal("1.00"),
                        currency="USD",
                        audience={"market": "US", "language": "English", "target_cpi": 3.0},
                        status="active",
                    )
                    session.add(campaign)
                    await session.flush()

                campaign_rows: list[dict[str, Any]] = []
                for creative_index in range(CREATIVES_PER_CAMPAIGN):
                    marker = f"demo-fixture:{tenant_index + 1}:{platform_index + 1}:{creative_index + 1}"
                    creative = await session.scalar(
                        select(Creative).where(
                            Creative.tenant_id == tenant.tenant_id,
                            Creative.source_skill == "demo_fixture",
                            Creative.script == marker,
                        )
                    )
                    if creative is None:
                        creative = Creative(
                            tenant_id=tenant.tenant_id,
                            selling_points=["demo", marker],
                            market="US",
                            language="English",
                            script=marker,
                            copy=f"Demo creative {creative_index + 1}",
                            storyboard={"fixture": True},
                            source_skill="demo_fixture",
                            version=1,
                        )
                        session.add(creative)
                        await session.flush()

                    for day_index in range(DAYS):
                        metric_date = start_date + timedelta(days=day_index)
                        row = _metric_row(
                            tenant_id=tenant.tenant_id,
                            campaign_id=campaign.id,
                            creative_id=creative.id,
                            tenant_index=tenant_index,
                            platform_index=platform_index,
                            creative_index=creative_index,
                            day_index=day_index,
                            metric_date=metric_date,
                        )
                        campaign_rows.append(row)
                    existing_review = await session.scalar(
                        select(ReviewRecord).where(
                            ReviewRecord.tenant_id == tenant.tenant_id,
                            ReviewRecord.object_type == "creative",
                            ReviewRecord.object_id == creative.id,
                            ReviewRecord.hitl_node == "demo_fixture",
                        )
                    )
                    if existing_review is None:
                        session.add(
                            ReviewRecord(
                                tenant_id=tenant.tenant_id,
                                object_type="creative",
                                object_id=creative.id,
                                scorecard={"quality": 0.8, "compliance": 1.0},
                                conclusion="approved" if creative_index < 2 else "re_review",
                                reviewer="demo-fixture",
                                hitl_node="demo_fixture",
                            )
                        )

                campaign_spend = sum((Decimal(str(row["spend"])) for row in campaign_rows), Decimal("0"))
                campaign.budget = (campaign_spend / Decimal("0.9")).quantize(Decimal("0.01"))
                for row in campaign_rows:
                    row["spend"] = Decimal(str(row["spend"]))
                fixture_rows[fixture_name].extend(campaign_rows)
                fixture_rows["bi"].extend(campaign_rows)

            fixture_badcase = await session.scalar(
                select(BadCase).where(
                    BadCase.tenant_id == tenant.tenant_id,
                    BadCase.skill_name == "demo_fixture",
                )
            )
            if fixture_badcase is None:
                session.add(
                    BadCase(
                        tenant_id=tenant.tenant_id,
                        raw_input={"fixture_key": f"pilot-{tenant_index + 1}"},
                        error_type="ExampleValidationCase",
                        expected_output={"status": "valid structured output"},
                        skill_name="demo_fixture",
                        reproduction_status="reproduced",
                    )
                )
        await session.flush()

        values = [
            {
                **row,
                "date": date.fromisoformat(row["date"]),
                "cpi": Decimal(str(row["cpi"])),
                "cvr": Decimal(str(row["cvr"])),
                "roi": Decimal(str(row["roi"])),
                "retention_d1": Decimal(str(row["retention_d1"])),
                "spend": Decimal(str(row["spend"])),
            }
            for source_rows in fixture_rows.values()
            if source_rows is not fixture_rows["bi"]
            for row in source_rows
        ]
        stmt = insert(MetricSnapshot).values(values)
        stmt = stmt.on_conflict_do_update(
            index_elements=["creative_id", "date"],
            set_={
                "tenant_id": stmt.excluded.tenant_id,
                "campaign_id": stmt.excluded.campaign_id,
                "cpi": stmt.excluded.cpi,
                "cvr": stmt.excluded.cvr,
                "roi": stmt.excluded.roi,
                "retention_d1": stmt.excluded.retention_d1,
                "spend": stmt.excluded.spend,
            },
        )
        await session.execute(stmt)
        await session.commit()

    FIXTURE_DIR.mkdir(parents=True, exist_ok=True)
    for fixture_name, rows in fixture_rows.items():
        serializable = [
            {key: (str(value) if isinstance(value, Decimal) else value) for key, value in row.items()}
            for row in rows
        ]
        (FIXTURE_DIR / f"{fixture_name}.json").write_text(
            json.dumps(serializable, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return {"tenants": TENANT_COUNT, "days": DAYS, "snapshots": len(values), "start_date": start_date.isoformat(), "end_date": end_date.isoformat()}


async def main() -> None:
    result = await seed_demo_fixtures()
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
