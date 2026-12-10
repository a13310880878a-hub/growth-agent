"""Shared contracts for campaign metric adapters."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date
from pathlib import Path
from typing import Any

from pydantic import BaseModel, model_validator

from app.db.models import MetricSnapshot


class DateRange(BaseModel):
    """Inclusive date range for external metric requests."""

    start_date: date
    end_date: date

    @model_validator(mode="after")
    def validate_range(self) -> "DateRange":
        if self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date")
        return self


class MetricsAdapter(ABC):
    """Normalized interface shared by platform and BI metric sources."""

    source_name: str
    fixture_path: Path

    @abstractmethod
    async def fetch_metrics(
        self, campaign_ids: list[int], date_range: DateRange
    ) -> list[MetricSnapshot]:
        """Fetch normalized daily snapshots for selected campaigns and dates."""


class FixtureMockAdapter(MetricsAdapter):
    """Read the current fixture dataset and expose ORM-compatible snapshots."""

    def __init__(self, source_name: str, fixture_path: Path | None = None) -> None:
        self.source_name = source_name
        self.fixture_path = fixture_path or Path(__file__).parent / "fixtures" / f"{source_name}.json"

    async def fetch_metrics(
        self, campaign_ids: list[int], date_range: DateRange
    ) -> list[MetricSnapshot]:
        wanted = set(campaign_ids)
        if not self.fixture_path.exists():
            return []
        import json

        rows: list[dict[str, Any]] = json.loads(self.fixture_path.read_text(encoding="utf-8"))
        return [
            MetricSnapshot(
                tenant_id=int(row["tenant_id"]),
                campaign_id=int(row["campaign_id"]),
                creative_id=int(row["creative_id"]),
                date=date.fromisoformat(row["date"]),
                cpi=row.get("cpi"),
                cvr=row.get("cvr"),
                roi=row.get("roi"),
                retention_d1=row.get("retention_d1"),
                spend=row.get("spend"),
            )
            for row in rows
            if int(row["campaign_id"]) in wanted
            and date_range.start_date <= date.fromisoformat(row["date"]) <= date_range.end_date
        ]


class RealAdapter(MetricsAdapter):
    """Future API adapter contract; credentials and HTTP integration are TODO."""

    def __init__(self, source_name: str) -> None:
        self.source_name = source_name
        self.fixture_path = Path()

    async def fetch_metrics(
        self, campaign_ids: list[int], date_range: DateRange
    ) -> list[MetricSnapshot]:
        """TODO: call the provider API and normalize its response."""

        del campaign_ids, date_range
        raise NotImplementedError(f"Real {self.source_name} API integration is not implemented")
