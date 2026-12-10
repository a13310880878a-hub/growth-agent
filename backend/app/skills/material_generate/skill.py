"""Structured, retrying batch generation of localized advertising creatives."""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any, Callable, Literal

from openai import APIError, AsyncOpenAI
from pydantic import Field, PrivateAttr, field_validator

from app.core.config import settings
from app.memory.long_term import upsert_memory
from app.skills.base import BaseSkill, SkillExecutionError, SkillInput, SkillOutput

Platform = Literal["tiktok", "google", "meta"]
PROMPT_VERSION = "v1"
PROMPT_PATH = Path(__file__).parent / "prompts" / f"{PROMPT_VERSION}.md"


class BrandInfo(SkillInput):
    """Brand constraints supplied to the generator."""

    name: str = Field(min_length=1, max_length=160)
    voice: str = Field(default="clear and natural", max_length=500)
    guidelines: list[str] = Field(default_factory=list, max_length=30)


class MaterialGenerateInput(SkillInput):
    """Structured input for generating multiple advertising creative variants."""

    tenant_id: int = Field(gt=0)
    selling_points: list[str] = Field(min_length=1, max_length=30)
    market: str = Field(min_length=2, max_length=100)
    language: str = Field(min_length=2, max_length=60)
    platform: Platform
    brand_info: BrandInfo
    variant_count: int = Field(default=3, ge=1, le=20)

    @field_validator("selling_points")
    @classmethod
    def selling_points_must_be_nonblank(cls, values: list[str]) -> list[str]:
        cleaned = [value.strip() for value in values]
        if any(not value for value in cleaned):
            raise ValueError("selling_points must not contain blank values")
        return cleaned


class StoryboardScene(SkillOutput):
    """One ordered scene in a short-form video storyboard."""

    visual: str = Field(min_length=1, max_length=1000)
    voiceover: str = Field(min_length=1, max_length=1000)
    duration_seconds: int = Field(ge=1, le=60)


class MaterialVariant(SkillOutput):
    """One script, copy block, and structured storyboard variation."""

    script: str = Field(min_length=1, max_length=6000)
    copy_text: str = Field(alias="copy", serialization_alias="copy", min_length=1, max_length=2000)
    storyboard: list[StoryboardScene] = Field(min_length=1, max_length=30)


class MaterialGenerateOutput(SkillOutput):
    """Schema-constrained batch of generated material variants."""

    variants: list[MaterialVariant] = Field(min_length=1, max_length=20)
    _latency_ms: float = PrivateAttr(default=0.0)
    _token_cost: float = PrivateAttr(default=0.0)
    _token_usage: int = PrivateAttr(default=0)
    _unsupported_claims: list[str] = PrivateAttr(default_factory=list)

    @property
    def latency_ms(self) -> float:
        return self._latency_ms

    @property
    def token_cost(self) -> float:
        return self._token_cost

    @property
    def token_usage(self) -> int:
        return self._token_usage

    @property
    def unsupported_claims(self) -> list[str]:
        return self._unsupported_claims


class MaterialGenerateSkill(BaseSkill[MaterialGenerateInput, MaterialGenerateOutput]):
    """Generate schema-validated variants, reject likely fabricated claims, persist results."""

    skill_name = "material_generate"
    version = "1.0.0"
    prompt_version = PROMPT_VERSION

    def __init__(
        self,
        *,
        prompt_version: str = PROMPT_VERSION,
        client: Any | None = None,
        memory_writer: Callable[..., Any] | None = None,
        badcase_writer: Callable[..., Any] | None = None,
    ) -> None:
        prompt_path = Path(__file__).parent / "prompts" / f"{prompt_version}.md"
        if not prompt_path.is_file():
            raise ValueError(f"Unsupported prompt version: {prompt_version}")
        self.prompt_version = prompt_version
        self._prompt_path = prompt_path
        self._client = client
        self._memory_writer = memory_writer or upsert_memory
        self._badcase_writer = badcase_writer or self._write_badcase

    async def _write_badcase(self, *, kind: str, content: str, metadata: dict[str, Any]) -> Any:
        return await upsert_memory(kind, content, metadata)

    def _render_prompt(self, input: MaterialGenerateInput) -> str:
        prompt = self._prompt_path.read_text(encoding="utf-8")
        substitutions = {
            "{variant_count}": str(input.variant_count),
            "{selling_points}": "\n".join(f"- {point}" for point in input.selling_points),
            "{market}": input.market,
            "{language}": input.language,
            "{platform}": input.platform,
            "{brand_info}": input.brand_info.model_dump_json(indent=2),
        }
        for placeholder, value in substitutions.items():
            prompt = prompt.replace(placeholder, value)
        return prompt

    async def _request_structured_output(self, prompt: str) -> tuple[MaterialGenerateOutput, int]:
        client = self._client or AsyncOpenAI(api_key=settings.openai_api_key, max_retries=0)
        response = await client.beta.chat.completions.parse(
            model=settings.openai_model,
            messages=[
                {"role": "system", "content": "Follow the supplied creative brief and output schema exactly."},
                {"role": "user", "content": prompt},
            ],
            response_format=MaterialGenerateOutput,
        )
        message = response.choices[0].message
        parsed = getattr(message, "parsed", None)
        output = parsed if isinstance(parsed, MaterialGenerateOutput) else MaterialGenerateOutput.model_validate_json(message.content or "")
        usage = getattr(response, "usage", None)
        tokens = int(getattr(usage, "total_tokens", 0) or 0)
        return output, tokens

    @staticmethod
    def _detect_unsupported_claims(output: MaterialGenerateOutput) -> list[str]:
        text = "\n".join(
            [f"{variant.script}\n{variant.copy_text}" for variant in output.variants]
            + [scene.voiceover for variant in output.variants for scene in variant.storyboard]
        )
        patterns = (
            r"\b\d+(?:\.\d+)?\s*%(?=\s|$|[.,;:!?])",
            r"\b(?:guaranteed?|guarantees|proven|clinically proven|number one|#1)\b",
            r"\b(?:increase|boost|improve|save)\b.{0,45}\bby\s+\d+(?:\.\d+)?\b",
        )
        return [match.group(0) for pattern in patterns for match in re.finditer(pattern, text, re.IGNORECASE)]

    async def _record_badcase(
        self, input: MaterialGenerateInput, *, error_type: str, output: str
    ) -> None:
        metadata = {
            "tenant_id": input.tenant_id,
            "skill_name": self.skill_name,
            "error_type": error_type,
            "expected_output": {"schema": MaterialGenerateOutput.model_json_schema()},
        }
        try:
            result = self._badcase_writer(
                kind="badcase",
                content=f"Input: {input.model_dump_json()}\nInvalid output: {output}",
                metadata=metadata,
            )
            if hasattr(result, "__await__"):
                await result
        except Exception:
            # Preserve the generation error; deployments should monitor failed
            # badcase persistence separately.
            return

    async def run(self, input: MaterialGenerateInput) -> MaterialGenerateOutput:
        """Generate, validate, retry once on invalid output, then persist variants."""

        started = time.perf_counter()
        prompt = self._render_prompt(input)
        output: MaterialGenerateOutput | None = None
        last_error: Exception | None = None
        raw_invalid_output = ""
        total_tokens = 0
        for attempt in range(2):
            try:
                candidate, tokens = await self._request_structured_output(prompt)
                total_tokens += tokens
                if len(candidate.variants) != input.variant_count:
                    raise ValueError(
                        f"Expected {input.variant_count} variants, received {len(candidate.variants)}"
                    )
                unsupported = self._detect_unsupported_claims(candidate)
                if unsupported:
                    candidate._unsupported_claims = unsupported
                    raise ValueError(f"Potential unsupported claims: {unsupported}")
                output = candidate
                break
            except Exception as exc:
                last_error = exc
                raw_invalid_output = str(exc)
                if isinstance(exc, APIError):
                    raise SkillExecutionError(
                        self.skill_name,
                        f"LLM provider request failed ({exc}); this case was not scored as a Skill failure",
                        attempts=attempt + 1,
                    ) from exc
                if attempt == 0:
                    prompt += "\n\nCorrection: your prior response failed schema or factuality checks. Return a compliant response without unsupported numeric or guaranteed claims."
        if output is None:
            await self._record_badcase(input, error_type=type(last_error).__name__, output=raw_invalid_output)
            raise SkillExecutionError(
                self.skill_name,
                f"Structured generation failed after two attempts: {last_error}",
                attempts=2,
            ) from last_error

        output._latency_ms = (time.perf_counter() - started) * 1000
        output._token_usage = total_tokens
        output._token_cost = total_tokens / 1000 * settings.llm_cost_per_1k_tokens_usd
        for index, variant in enumerate(output.variants):
            result = self._memory_writer(
                kind="creative",
                content=variant.model_dump_json(by_alias=True),
                metadata={
                    "tenant_id": input.tenant_id,
                    "skill_name": self.skill_name,
                    "prompt_version": self.prompt_version,
                    "market": input.market,
                    "language": input.language,
                    "platform": input.platform,
                    "variant_index": index,
                },
            )
            if hasattr(result, "__await__"):
                await result
        return output
