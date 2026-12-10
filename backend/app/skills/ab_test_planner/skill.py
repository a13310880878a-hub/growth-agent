"""Create reproducible A/B test groups and daily budgets from a campaign brief."""

from __future__ import annotations

import time
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable, Literal

from pydantic import Field, PrivateAttr, ValidationError, model_validator

from app.memory.long_term import upsert_memory
from app.skills.base import BaseSkill, SkillExecutionError, SkillInput, SkillOutput

PROMPT_VERSION = "v1"
POLICY_PATH = Path(__file__).parent / "prompts" / f"{PROMPT_VERSION}.md"
Money = Decimal


class AudienceSegment(SkillInput):
    """A market and language segment that can be matched to creatives."""

    segment_id: str = Field(min_length=1, max_length=100)
    market: str = Field(min_length=2, max_length=100)
    language: str = Field(min_length=2, max_length=60)
    estimated_size: int = Field(gt=0)


class CreativeCandidate(SkillInput):
    """A generated creative eligible for the planned experiment."""

    creative_id: str = Field(min_length=1, max_length=120)
    market: str = Field(min_length=2, max_length=100)
    language: str = Field(min_length=2, max_length=60)


class StopThresholds(SkillInput):
    """Required metric guardrails for pausing or evaluating a test group."""

    max_cpi: Decimal = Field(gt=0, max_digits=14, decimal_places=4)
    min_cvr: Decimal = Field(gt=0, le=1, max_digits=8, decimal_places=6)
    min_roi: Decimal = Field(ge=0, max_digits=10, decimal_places=4)
    min_sample_size: int = Field(gt=0)


class ABTestPlannerInput(SkillInput):
    """Tenant, campaign budget, target audience, guardrails, and creative pool."""

    tenant_id: int = Field(gt=0)
    total_budget: Money = Field(gt=0, max_digits=14, decimal_places=2)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    audience: list[AudienceSegment] = Field(min_length=1, max_length=100)
    thresholds: StopThresholds
    creatives: list[CreativeCandidate] = Field(min_length=2, max_length=50)
    start_date: date
    duration_days: int = Field(default=7, ge=1, le=90)

    @model_validator(mode="after")
    def validate_plan_inputs(self) -> "ABTestPlannerInput":
        creative_ids = [creative.creative_id for creative in self.creatives]
        segment_ids = [segment.segment_id for segment in self.audience]
        if len(creative_ids) != len(set(creative_ids)):
            raise ValueError("creative_id values must be unique")
        if len(segment_ids) != len(set(segment_ids)):
            raise ValueError("audience segment_id values must be unique")
        audience_locales = {
            (segment.market.casefold(), segment.language.casefold()) for segment in self.audience
        }
        unmatched = [
            creative.creative_id
            for creative in self.creatives
            if (creative.market.casefold(), creative.language.casefold()) not in audience_locales
        ]
        if unmatched:
            raise ValueError(f"Creatives have no matching audience market/language: {unmatched}")
        if self.total_budget < Decimal(len(self.creatives)) / Decimal(100):
            raise ValueError("total_budget must allocate at least one currency cent per creative")
        return self


class StopCondition(SkillOutput):
    """One machine-readable rule for evaluating or stopping a test group."""

    metric: Literal["cpi", "cvr", "roi", "sample_size", "duration_days"]
    operator: Literal["gt", "lt", "gte", "elapsed"]
    value: Decimal | int
    action: Literal["pause_group", "evaluate_group"]


class TestGroup(SkillOutput):
    """A creative's audience assignment and total experiment budget."""

    group_id: str
    creative_id: str
    market: str
    language: str
    audience_segment_ids: list[str]
    allocation_percent: Decimal
    budget: Decimal
    currency: str
    stop_conditions: list[StopCondition]


class DailyScheduleRow(SkillOutput):
    """A daily budget allocation for one group, including zero-spend days."""

    group_id: str
    day_number: int = Field(ge=1)
    date: date
    budget: Decimal = Field(ge=0)
    currency: str


class ABTestPlannerOutput(SkillOutput):
    """Validated test matrix, schedule, and policy version."""

    prompt_version: str
    status: Literal["planned"]
    start_date: date
    end_date: date
    duration_days: int
    total_budget: Decimal
    currency: str
    test_matrix: list[TestGroup]
    schedule: list[DailyScheduleRow]
    _latency_ms: float = PrivateAttr(default=0.0)

    @property
    def latency_ms(self) -> float:
        return self._latency_ms


class ABTestPlannerSkill(BaseSkill[ABTestPlannerInput, ABTestPlannerOutput]):
    """Deterministically split campaign budget across matched creative groups."""

    skill_name = "ab_test_planner"
    version = "1.0.0"
    prompt_version = PROMPT_VERSION

    def __init__(self, *, badcase_writer: Callable[..., Any] | None = None) -> None:
        self._badcase_writer = badcase_writer or upsert_memory

    async def _record_badcase(self, input: ABTestPlannerInput, error: Exception) -> None:
        try:
            result = self._badcase_writer(
                kind="badcase",
                content=(
                    f"Input: {input.model_dump_json()}\n"
                    f"Output validation error: {type(error).__name__}: {error}"
                ),
                metadata={
                    "tenant_id": input.tenant_id,
                    "skill_name": self.skill_name,
                    "error_type": type(error).__name__,
                    "expected_output": {"schema": ABTestPlannerOutput.model_json_schema()},
                },
            )
            if hasattr(result, "__await__"):
                await result
        except Exception:
            # A persistence outage must not hide the plan validation failure.
            return

    @staticmethod
    def _stop_conditions(thresholds: StopThresholds, duration_days: int) -> list[dict[str, Any]]:
        return [
            {"metric": "cpi", "operator": "gt", "value": thresholds.max_cpi, "action": "pause_group"},
            {"metric": "cvr", "operator": "lt", "value": thresholds.min_cvr, "action": "pause_group"},
            {"metric": "roi", "operator": "lt", "value": thresholds.min_roi, "action": "pause_group"},
            {
                "metric": "sample_size",
                "operator": "gte",
                "value": thresholds.min_sample_size,
                "action": "evaluate_group",
            },
            {"metric": "duration_days", "operator": "elapsed", "value": duration_days, "action": "evaluate_group"},
        ]

    @staticmethod
    def _allocate_cents(total: Decimal, count: int) -> list[int]:
        cents = int(total * 100)
        base, remainder = divmod(cents, count)
        return [base + int(index < remainder) for index in range(count)]

    def _build_plan(self, input: ABTestPlannerInput) -> dict[str, Any]:
        # Read the versioned policy file so missing packaged policy is caught by
        # the same badcase path as any other plan-construction failure.
        policy = POLICY_PATH.read_text(encoding="utf-8")
        if not policy.strip():
            raise ValueError("The versioned planning policy is empty")

        allocations = self._allocate_cents(input.total_budget, len(input.creatives))
        groups: list[dict[str, Any]] = []
        schedule: list[dict[str, Any]] = []
        for index, (creative, total_cents) in enumerate(zip(input.creatives, allocations, strict=True)):
            group_id = f"group-{index + 1:02d}"
            matching_segments = [
                segment
                for segment in input.audience
                if segment.market.casefold() == creative.market.casefold()
                and segment.language.casefold() == creative.language.casefold()
            ]
            group_budget = (Decimal(total_cents) / Decimal(100)).quantize(Decimal("0.01"))
            daily_cents = self._allocate_integer(total_cents, input.duration_days)
            groups.append(
                {
                    "group_id": group_id,
                    "creative_id": creative.creative_id,
                    "market": creative.market,
                    "language": creative.language,
                    "audience_segment_ids": [segment.segment_id for segment in matching_segments],
                    "allocation_percent": (Decimal(total_cents) * Decimal(100) / int(input.total_budget * 100)).quantize(Decimal("0.01")),
                    "budget": group_budget,
                    "currency": input.currency,
                    "stop_conditions": self._stop_conditions(input.thresholds, input.duration_days),
                }
            )
            for day_index, cents in enumerate(daily_cents):
                schedule.append(
                    {
                        "group_id": group_id,
                        "day_number": day_index + 1,
                        "date": input.start_date + timedelta(days=day_index),
                        "budget": (Decimal(cents) / Decimal(100)).quantize(Decimal("0.01")),
                        "currency": input.currency,
                    }
                )

        return {
            "prompt_version": self.prompt_version,
            "status": "planned",
            "start_date": input.start_date,
            "end_date": input.start_date + timedelta(days=input.duration_days - 1),
            "duration_days": input.duration_days,
            "total_budget": input.total_budget,
            "currency": input.currency,
            "test_matrix": groups,
            "schedule": schedule,
        }

    @staticmethod
    def _allocate_integer(total: int, count: int) -> list[int]:
        base, remainder = divmod(total, count)
        return [base + int(index < remainder) for index in range(count)]

    async def run(self, input: ABTestPlannerInput) -> ABTestPlannerOutput:
        """Build and schema-validate the plan; log malformed output as a badcase."""

        started = time.perf_counter()
        try:
            output = ABTestPlannerOutput.model_validate(self._build_plan(input))
        except (ValidationError, ValueError, OSError) as exc:
            await self._record_badcase(input, exc)
            raise SkillExecutionError(
                self.skill_name,
                f"Test plan failed output validation: {exc}",
                attempts=1,
            ) from exc
        output._latency_ms = (time.perf_counter() - started) * 1000
        return output
