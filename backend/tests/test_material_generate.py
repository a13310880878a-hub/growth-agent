"""Unit tests for structured material generation and its guardrails."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import ValidationError

from app.skills.base import SkillExecutionError
from app.skills.material_generate import (
    MaterialGenerateInput,
    MaterialGenerateOutput,
    MaterialGenerateSkill,
)


def make_input(**overrides: Any) -> MaterialGenerateInput:
    values = {
        "tenant_id": 9,
        "selling_points": ["water resistant", "easy to carry"],
        "market": "United States",
        "language": "English",
        "platform": "tiktok",
        "brand_info": {"name": "Northstar", "voice": "friendly", "guidelines": ["Use plain language"]},
        "variant_count": 3,
    }
    values.update(overrides)
    return MaterialGenerateInput.model_validate(values)


def make_output(copy_text: str = "Ready for your next trip.") -> MaterialGenerateOutput:
    return MaterialGenerateOutput.model_validate(
        {
            "variants": [
                {
                    "script": f"Show the product in use. {copy_text}",
                    "copy": copy_text,
                    "storyboard": [
                        {"visual": "A traveler packs a bag.", "voiceover": "Pack light.", "duration_seconds": 5}
                    ],
                }
                for _ in range(3)
            ]
        }
    )


class FakeCompletions:
    def __init__(self, outputs: list[Any]) -> None:
        self.outputs = outputs
        self.prompts: list[str] = []

    async def parse(self, **kwargs: Any) -> Any:
        self.prompts.append(kwargs["messages"][1]["content"])
        output = self.outputs.pop(0)
        if isinstance(output, Exception):
            raise output
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(parsed=output, content=None))],
            usage=SimpleNamespace(total_tokens=42),
        )


def fake_client(outputs: list[Any]) -> tuple[Any, FakeCompletions]:
    completions = FakeCompletions(outputs)
    client = SimpleNamespace(
        beta=SimpleNamespace(chat=SimpleNamespace(completions=completions))
    )
    return client, completions


@pytest.mark.asyncio
async def test_material_generate_returns_structured_variants_and_persists_memory() -> None:
    client, _ = fake_client([make_output()])
    remembered: list[dict[str, Any]] = []

    async def memory_writer(**kwargs: Any) -> None:
        remembered.append(kwargs)

    skill = MaterialGenerateSkill(client=client, memory_writer=memory_writer)
    output = await skill.run(make_input())

    assert len(output.variants) == 3
    assert output.variants[0].storyboard[0].duration_seconds == 5
    assert len(remembered) == 3
    assert all(row["kind"] == "creative" and row["metadata"]["tenant_id"] == 9 for row in remembered)
    assert set(skill.evaluate(output)) == {
        "task_success", "schema_compliance", "factuality", "human_adoption", "latency_ms", "token_cost"
    }


def test_material_generate_rejects_malformed_input() -> None:
    with pytest.raises(ValidationError):
        MaterialGenerateInput.model_validate(
            {
                "tenant_id": 9,
                "selling_points": ["  "],
                "market": "US",
                "language": "English",
                "platform": "unknown",
                "brand_info": {"name": "Northstar"},
            }
        )


@pytest.mark.asyncio
async def test_material_generate_detects_hallucination_retries_and_records_badcase() -> None:
    hallucinated = make_output("Guaranteed to boost conversions by 300%.")
    client, completions = fake_client([hallucinated, hallucinated])
    badcases: list[dict[str, Any]] = []

    async def badcase_writer(**kwargs: Any) -> None:
        badcases.append(kwargs)

    skill = MaterialGenerateSkill(
        client=client,
        memory_writer=lambda **_kwargs: None,
        badcase_writer=badcase_writer,
    )
    with pytest.raises(SkillExecutionError, match="after two attempts"):
        await skill.run(make_input())

    assert len(completions.prompts) == 2
    assert "Correction:" in completions.prompts[1]
    assert len(badcases) == 1
    assert badcases[0]["kind"] == "badcase"
    assert badcases[0]["metadata"]["error_type"] == "ValueError"
