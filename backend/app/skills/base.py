"""Typed contract and shared six-dimension evaluator for agent Skills."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Generic, TypeVar

from pydantic import BaseModel, ConfigDict

InputT = TypeVar("InputT", bound=BaseModel)
OutputT = TypeVar("OutputT", bound=BaseModel)


class SkillInput(BaseModel):
    """Strict base for structured Skill inputs."""

    model_config = ConfigDict(extra="forbid")


class SkillOutput(BaseModel):
    """Strict base for structured Skill outputs."""

    model_config = ConfigDict(extra="forbid")


class BaseSkill(ABC, Generic[InputT, OutputT]):
    """Abstract Skill interface with standard metadata and evaluation output."""

    skill_name: str
    version: str
    prompt_version: str

    @abstractmethod
    async def run(self, input: InputT) -> OutputT:
        """Run the Skill and return its validated structured output."""

    def evaluate(self, output: OutputT) -> dict[str, float | None]:
        """Return the common six-dimension score record.

        ``token_cost`` is zero until a provider price is configured. The Skill
        can attach private runtime measurements consumed here.
        """

        schema_ok = isinstance(output, BaseModel)
        factuality = float(not bool(getattr(output, "unsupported_claims", [])))
        return {
            "task_success": float(schema_ok),
            "schema_compliance": float(schema_ok),
            "factuality": factuality,
            "human_adoption": None,
            "latency_ms": float(getattr(output, "latency_ms", 0.0)),
            "token_cost": float(getattr(output, "token_cost", 0.0)),
        }


class SkillExecutionError(RuntimeError):
    """Raised when a Skill cannot return a valid output after its retry budget."""

    def __init__(self, skill_name: str, message: str, *, attempts: int = 1) -> None:
        super().__init__(message)
        self.skill_name = skill_name
        self.attempts = attempts
