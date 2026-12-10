"""Placeholder interface for prompt A/B evaluation."""

from __future__ import annotations

from typing import Any, Protocol

from pydantic import BaseModel, Field


class PromptVariant(BaseModel):
    """One versioned prompt and the evaluation examples to run against it."""

    prompt_version: str
    template: str


class PromptABResult(BaseModel):
    """Placeholder result for later automated prompt comparison."""

    status: str = "not_implemented"
    winner: str | None = None
    scores: dict[str, float] = Field(default_factory=dict)
    notes: str = "Prompt A/B evaluation is reserved for a later stage."


class PromptABEvaluator(Protocol):
    """Interface a later evaluator will implement."""

    async def evaluate(
        self, *, prompt_a: PromptVariant, prompt_b: PromptVariant, dataset: list[dict[str, Any]]
    ) -> PromptABResult: ...


async def evaluate_prompt_ab(
    *, prompt_a: PromptVariant, prompt_b: PromptVariant, dataset: list[dict[str, Any]]
) -> PromptABResult:
    """Return an explicit placeholder without implying an evaluation ran."""

    del prompt_a, prompt_b, dataset
    return PromptABResult()
