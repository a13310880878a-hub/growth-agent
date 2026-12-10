"""Boundary tests for deterministic A/B test planning."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from app.skills.ab_test_planner import ABTestPlannerInput, ABTestPlannerSkill
from app.skills.base import SkillExecutionError


def make_input(**overrides: Any) -> ABTestPlannerInput:
    values: dict[str, Any] = {
        "tenant_id": 12,
        "total_budget": "1000.00",
        "currency": "USD",
        "audience": [
            {"segment_id": "us-en", "market": "US", "language": "English", "estimated_size": 50000}
        ],
        "thresholds": {
            "max_cpi": "4.50",
            "min_cvr": "0.025",
            "min_roi": "1.20",
            "min_sample_size": 1000,
        },
        "creatives": [
            {"creative_id": "cr-101", "market": "US", "language": "English"},
            {"creative_id": "cr-102", "market": "US", "language": "English"},
        ],
        "start_date": date(2026, 12, 8),
        "duration_days": 7,
    }
    values.update(overrides)
    return ABTestPlannerInput.model_validate(values)


@pytest.mark.asyncio
async def test_empty_creative_pool_is_rejected_and_invalid_output_is_recorded() -> None:
    with pytest.raises(ValidationError):
        make_input(creatives=[])

    records: list[dict[str, Any]] = []

    async def badcase_writer(**kwargs: Any) -> None:
        records.append(kwargs)

    skill = ABTestPlannerSkill(badcase_writer=badcase_writer)
    skill._build_plan = lambda _input: {"status": "invalid"}  # type: ignore[method-assign]
    with pytest.raises(SkillExecutionError, match="output validation"):
        await skill.run(make_input())

    assert len(records) == 1
    assert records[0]["kind"] == "badcase"
    assert records[0]["metadata"]["skill_name"] == "ab_test_planner"
    assert records[0]["metadata"]["error_type"] == "ValidationError"


def test_extreme_numeric_values_are_rejected() -> None:
    with pytest.raises(ValidationError):
        make_input(total_budget="1e100")

    with pytest.raises(ValidationError):
        make_input(duration_days=91)


@pytest.mark.asyncio
async def test_cross_language_audience_matching_and_budget_conservation() -> None:
    input = make_input(
        total_budget="10.01",
        currency="CNY",
        audience=[
            {"segment_id": "jp-ja", "market": "日本", "language": "日本語", "estimated_size": 2000}
        ],
        creatives=[
            {"creative_id": "素材-甲", "market": "日本", "language": "日本語"},
            {"creative_id": "素材-乙", "market": "日本", "language": "日本語"},
        ],
        duration_days=3,
    )
    output = await ABTestPlannerSkill(badcase_writer=lambda **_kwargs: None).run(input)

    assert [group.language for group in output.test_matrix] == ["日本語", "日本語"]
    assert all(group.audience_segment_ids == ["jp-ja"] for group in output.test_matrix)
    assert sum((group.budget for group in output.test_matrix), Decimal("0")) == Decimal("10.01")
    for group in output.test_matrix:
        daily_total = sum(
            (row.budget for row in output.schedule if row.group_id == group.group_id), Decimal("0")
        )
        assert daily_total == group.budget
    assert output.end_date == date(2026, 12, 10)
