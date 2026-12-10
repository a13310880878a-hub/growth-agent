"""YAML-configured rules for creative decay, CPI spikes, and budget mismatch."""

from __future__ import annotations

import time
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable, Literal

import yaml
from pydantic import Field, PrivateAttr, ValidationError

from app.core.config import settings
from app.memory.long_term import upsert_memory
from app.skills.base import BaseSkill, SkillExecutionError, SkillInput, SkillOutput

PROMPT_VERSION = "v1"
RULES_PATH = Path(__file__).parent / "rules.yaml"
PROMPT_PATH = Path(__file__).parent / "prompts" / f"{PROMPT_VERSION}.md"


class MetricInput(SkillInput):
    """Normalized daily snapshot supplied by TK, Google, Meta, or BI."""

    tenant_id: int = Field(gt=0)
    campaign_id: int = Field(gt=0)
    creative_id: int = Field(gt=0)
    platform: Literal["TK", "Google", "Meta", "BI"]
    date: date
    cpi: Decimal | None = Field(default=None, ge=0)
    cvr: Decimal | None = Field(default=None, ge=0, le=1)
    roi: Decimal | None = None
    retention_d1: Decimal | None = Field(default=None, ge=0, le=1)
    spend: Decimal | None = Field(default=None, ge=0)


class CampaignSpend(SkillInput):
    """Campaign budget, period spend, and target CPI used by rules."""

    campaign_id: int = Field(gt=0)
    platform: Literal["TK", "Google", "Meta"]
    budget: Decimal = Field(gt=0)
    spend: Decimal = Field(ge=0)
    target_cpi: Decimal | None = Field(default=None, gt=0)


class AttributionInput(SkillInput):
    """Tenant-scoped normalized performance observations and campaign context."""

    tenant_id: int = Field(gt=0)
    metrics: list[MetricInput] = Field(min_length=1, max_length=100_000)
    campaigns: list[CampaignSpend] = Field(default_factory=list, max_length=10_000)


class AttributionAnomaly(SkillOutput):
    """A rule match with references and an operator recommendation."""

    anomaly_type: Literal["creative_decay", "cpi_anomaly", "budget_mismatch"]
    severity: Literal["low", "medium", "high"]
    campaign_id: int
    creative_id: int | None = None
    platform: str
    evidence: dict[str, Any]
    recommendation: str


class AttributionOutput(SkillOutput):
    """Rule-engine result containing all detected anomalies and rule version."""

    prompt_version: str
    rules_version: str
    tenant_id: int
    anomalies: list[AttributionAnomaly]
    recommendations: list[str]
    _latency_ms: float = PrivateAttr(default=0.0)

    @property
    def latency_ms(self) -> float:
        return self._latency_ms


class AttributionSkill(BaseSkill[AttributionInput, AttributionOutput]):
    """Apply configurable attribution rules without inventing missing data."""

    skill_name = "attribution"
    version = "1.0.0"
    prompt_version = PROMPT_VERSION

    def __init__(
        self,
        *,
        rules_path: Path | None = None,
        badcase_writer: Callable[..., Any] | None = None,
    ) -> None:
        self._rules_path = rules_path or settings.attribution_rules_path
        self._badcase_writer = badcase_writer or upsert_memory

    async def _record_badcase(self, input: AttributionInput, error: Exception) -> None:
        try:
            result = self._badcase_writer(
                kind="badcase",
                content=f"Input: {input.model_dump_json()}\nAttribution error: {type(error).__name__}: {error}",
                metadata={
                    "tenant_id": input.tenant_id,
                    "skill_name": self.skill_name,
                    "error_type": type(error).__name__,
                    "expected_output": {"schema": AttributionOutput.model_json_schema()},
                },
            )
            if hasattr(result, "__await__"):
                await result
        except Exception:
            return

    def _calculate(self, input: AttributionInput) -> dict[str, Any]:
        if not PROMPT_PATH.read_text(encoding="utf-8").strip():
            raise ValueError("Attribution prompt policy is empty")
        config: dict[str, Any] = yaml.safe_load(self._rules_path.read_text(encoding="utf-8"))
        decay = config["material_decay"]
        cpi_rules = config["cpi_anomaly"]
        budget_rules = config["budget_mismatch"]
        anomalies: list[dict[str, Any]] = []

        by_creative: dict[tuple[int, int], list[MetricInput]] = {}
        for metric in input.metrics:
            if metric.tenant_id != input.tenant_id:
                continue
            by_creative.setdefault((metric.campaign_id, metric.creative_id), []).append(metric)

        decline_days = int(decay["consecutive_decline_days"])
        required_window = decline_days + 1
        decline_ratio = Decimal(str(decay["minimum_total_decline_ratio"]))
        for (campaign_id, creative_id), rows in by_creative.items():
            rows.sort(key=lambda row: row.date)
            recent = rows[-required_window:]
            if len(recent) != required_window or any(row.roi is None for row in recent):
                continue
            dates_consecutive = all(
                recent[index].date - recent[index - 1].date == timedelta(days=1)
                for index in range(1, len(recent))
            )
            roi_values = [row.roi for row in recent]
            if dates_consecutive and all(roi_values[index] < roi_values[index - 1] for index in range(1, len(roi_values))):
                first_roi, last_roi = roi_values[0], roi_values[-1]
                if first_roi is not None and first_roi > 0 and (first_roi - last_roi) / first_roi >= decline_ratio:
                    anomalies.append(
                        {
                            "anomaly_type": "creative_decay",
                            "severity": "high",
                            "campaign_id": campaign_id,
                            "creative_id": creative_id,
                            "platform": recent[-1].platform,
                            "evidence": {
                                "roi_start": str(first_roi),
                                "roi_end": str(last_roi),
                                "decline_ratio": str((first_roi - last_roi) / first_roi),
                                "window_days": required_window,
                                "last_date": recent[-1].date.isoformat(),
                            },
                            "recommendation": "暂停该素材的新预算，制作新变体并安排复测。",
                        }
                    )

        campaigns = {campaign.campaign_id: campaign for campaign in input.campaigns}
        cpi_multiplier = Decimal(str(cpi_rules["target_multiplier"]))
        for metric in input.metrics:
            campaign = campaigns.get(metric.campaign_id)
            if metric.tenant_id != input.tenant_id or metric.cpi is None or campaign is None:
                continue
            if campaign.target_cpi is not None and metric.cpi > campaign.target_cpi * cpi_multiplier:
                anomalies.append(
                    {
                        "anomaly_type": "cpi_anomaly",
                        "severity": "medium",
                        "campaign_id": metric.campaign_id,
                        "creative_id": metric.creative_id,
                        "platform": metric.platform,
                        "evidence": {
                            "date": metric.date.isoformat(),
                            "cpi": str(metric.cpi),
                            "target_cpi": str(campaign.target_cpi),
                            "threshold": str(campaign.target_cpi * cpi_multiplier),
                        },
                        "recommendation": "检查受众与版位，降低该组预算并比较近三日转化。",
                    }
                )

        for campaign in input.campaigns:
            spend_ratio = campaign.spend / campaign.budget
            underuse = Decimal(str(budget_rules["underutilization_ratio"]))
            overrun = Decimal(str(budget_rules["overrun_ratio"]))
            if spend_ratio < underuse or spend_ratio > overrun:
                too_low = spend_ratio < underuse
                anomalies.append(
                    {
                        "anomaly_type": "budget_mismatch",
                        "severity": "medium" if too_low else "high",
                        "campaign_id": campaign.campaign_id,
                        "creative_id": None,
                        "platform": campaign.platform,
                        "evidence": {
                            "budget": str(campaign.budget),
                            "spend": str(campaign.spend),
                            "spend_ratio": str(spend_ratio),
                            "expected_range": [str(underuse), str(overrun)],
                        },
                        "recommendation": (
                            "核对投放上限和素材审核状态，调整预算至可消耗规模。"
                            if too_low
                            else "超出预算计划，立即收紧日预算并核查平台花费回传。"
                        ),
                    }
                )

        return {
            "prompt_version": self.prompt_version,
            "rules_version": "v1",
            "tenant_id": input.tenant_id,
            "anomalies": anomalies,
            "recommendations": list(dict.fromkeys(item["recommendation"] for item in anomalies)),
        }

    async def run(self, input: AttributionInput) -> AttributionOutput:
        """Run configured rules and persist any output/schema failure as badcase."""

        started = time.perf_counter()
        try:
            output = AttributionOutput.model_validate(self._calculate(input))
        except (ValidationError, ValueError, OSError, KeyError, TypeError) as exc:
            await self._record_badcase(input, exc)
            raise SkillExecutionError(self.skill_name, f"Attribution output failed validation: {exc}") from exc
        output._latency_ms = (time.perf_counter() - started) * 1000
        return output
