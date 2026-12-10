"""Batch Skill evaluation, LLM judging, prompt A/B analysis, and report output."""

from __future__ import annotations

import argparse
import asyncio
import html
import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from openai import APIError, AsyncOpenAI
from pydantic import BaseModel, Field, ValidationError

from app.core.config import settings
from app.eval.rubrics import QUALITY_RULES, scorecard
from app.memory.long_term import upsert_memory
from app.skills.ab_test_planner import ABTestPlannerInput, ABTestPlannerOutput, ABTestPlannerSkill
from app.skills.attribution import AttributionInput, AttributionOutput, AttributionSkill
from app.skills.base import SkillExecutionError
from app.skills.material_generate import MaterialGenerateInput, MaterialGenerateOutput, MaterialGenerateSkill

logger = logging.getLogger(__name__)
DATASET_DIR = Path(__file__).parent / "datasets"
REPORT_DIR = settings.eval_report_dir


class JudgeVerdict(BaseModel):
    """LLM-as-judge scores and brief evidence-based explanations."""

    task_success: float = Field(ge=0, le=1)
    factuality: float = Field(ge=0, le=1)
    human_adoption: float = Field(ge=0, le=1)
    task_reason: str
    factuality_reason: str
    adoption_reason: str


SKILL_REGISTRY: dict[str, tuple[type[BaseModel], type[BaseModel], Callable[..., Any]]] = {
    "material_generate": (MaterialGenerateInput, MaterialGenerateOutput, MaterialGenerateSkill),
    "ab_test_planner": (ABTestPlannerInput, ABTestPlannerOutput, ABTestPlannerSkill),
    "attribution": (AttributionInput, AttributionOutput, AttributionSkill),
}


def load_dataset(skill_name: str, dataset_path: Path | None = None) -> list[dict[str, Any]]:
    """Load and validate one JSONL benchmark file."""

    path = dataset_path or DATASET_DIR / f"{skill_name}.jsonl"
    if not path.is_file():
        raise FileNotFoundError(f"No evaluation dataset for skill {skill_name}: {path}")
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not rows:
        raise ValueError(f"Evaluation dataset is empty: {path}")
    return rows


def _is_llm_provider_error(error: BaseException) -> bool:
    """Detect provider/API failures through a SkillExecutionError chain."""

    seen: set[int] = set()
    current: BaseException | None = error
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        message = str(current).casefold()
        if isinstance(current, APIError):
            return True
        status_code = getattr(current, "status_code", None)
        if status_code == 429 and any(
            marker in message for marker in ("no credits remaining", "insufficient_quota", "billing hard limit")
        ):
            return True
        if any(marker in message for marker in ("no credits remaining", "insufficient_quota", "billing hard limit")):
            return True
        current = current.__cause__ or current.__context__
    return False


class EvaluationRunner:
    """Run a Skill on a versioned dataset and aggregate the rubric."""

    def __init__(
        self,
        *,
        client: Any | None = None,
        judge_client: Any | None = None,
        report_dir: Path = REPORT_DIR,
        badcase_writer: Callable[..., Any] | None = None,
    ) -> None:
        self._client = client
        self._judge_client = judge_client
        self._report_dir = report_dir
        self._badcase_writer = badcase_writer or upsert_memory

    async def _judge(
        self, *, skill_name: str, input_data: dict[str, Any], evidence: dict[str, Any], output: Any
    ) -> tuple[JudgeVerdict, int]:
        client = self._judge_client or AsyncOpenAI(api_key=settings.openai_api_key, max_retries=0)
        prompt = settings.eval_judge_prompt_path.read_text(encoding="utf-8")
        request = {
            "skill_name": skill_name,
            "input": input_data,
            "verified_facts": evidence.get("verified_facts", []),
            "expected_anomaly_types": evidence.get("expected_anomaly_types", []),
            "output": output,
        }
        response = await client.beta.chat.completions.parse(
            model=settings.eval_judge_model,
            messages=[
                {"role": "system", "content": prompt},
                {"role": "user", "content": json.dumps(request, ensure_ascii=False, default=str)},
            ],
            response_format=JudgeVerdict,
        )
        message = response.choices[0].message
        parsed = getattr(message, "parsed", None)
        verdict = parsed if isinstance(parsed, JudgeVerdict) else JudgeVerdict.model_validate_json(message.content or "")
        usage = getattr(response, "usage", None)
        return verdict, int(getattr(usage, "total_tokens", 0) or 0)

    def _new_skill(self, skill_name: str, prompt_version: str, captured_badcases: list[dict[str, Any]]) -> Any:
        if skill_name not in SKILL_REGISTRY:
            raise ValueError(f"Unsupported or not-yet-implemented skill: {skill_name}")

        async def capture(**kwargs: Any) -> None:
            captured_badcases.append(kwargs)

        if skill_name == "material_generate":
            async def no_memory_write(**_kwargs: Any) -> None:
                return None

            return MaterialGenerateSkill(
                prompt_version=prompt_version,
                client=self._client,
                memory_writer=no_memory_write,
                badcase_writer=capture,
            )
        skill_type = SKILL_REGISTRY[skill_name][2]
        if prompt_version != getattr(skill_type, "prompt_version", "v1"):
            raise ValueError(f"Skill {skill_name} does not support prompt version {prompt_version}")
        return skill_type(badcase_writer=capture)

    async def _persist_badcase(self, skill_name: str, case: dict[str, Any], error: str) -> bool:
        input_data = case.get("input", {})
        tenant_id = input_data.get("tenant_id")
        if not isinstance(tenant_id, int) or tenant_id <= 0:
            return False
        metadata = {
            "tenant_id": tenant_id,
            "skill_name": skill_name,
            "error_type": "EvaluationFailure",
            "expected_output": case.get("expected", {}),
            "reproduction_status": "reproduced",
            "memory_key": f"eval:{skill_name}:{case.get('case_id')}:{error[:80]}",
        }
        try:
            result = self._badcase_writer(
                kind="badcase",
                content=f"Evaluation case: {json.dumps(case, ensure_ascii=False, default=str)}\nFailure: {error}",
                metadata=metadata,
            )
            if hasattr(result, "__await__"):
                await result
            return True
        except Exception:
            logger.exception("Could not persist evaluation badcase %s", case.get("case_id"))
            return False

    async def run(
        self,
        skill_name: str,
        *,
        prompt_version: str = "v1",
        dataset_path: Path | None = None,
        persist_badcases: bool = True,
        write_reports: bool = True,
    ) -> dict[str, Any]:
        """Run every JSONL case, judge valid outputs, and write reports."""

        input_model, output_model, _skill_type = SKILL_REGISTRY.get(skill_name, (None, None, None))
        if input_model is None:
            raise ValueError(f"No runnable implementation registered for skill: {skill_name}")
        cases = load_dataset(skill_name, dataset_path)
        detail_rows: list[dict[str, Any]] = []
        badcase_written = 0
        blocked_reason: str | None = None

        for case in cases:
            captured_badcases: list[dict[str, Any]] = []
            expected = case.get("expected", {})
            started = time.perf_counter()
            output_model_instance = None
            failure: str | None = None
            was_badcase = False
            try:
                skill_input = input_model.model_validate(case["input"])
                skill = self._new_skill(skill_name, prompt_version, captured_badcases)
                output_model_instance = await skill.run(skill_input)
                output_model_instance = output_model.model_validate(
                    output_model_instance.model_dump(by_alias=True)
                )
            except (ValidationError, SkillExecutionError, ValueError, RuntimeError, OSError) as exc:
                failure = f"{type(exc).__name__}: {exc}"
                if _is_llm_provider_error(exc):
                    blocked_reason = str(exc)
                    detail_rows.append(
                        {
                            "case_id": case["case_id"],
                            "category": case.get("category", "unspecified"),
                            "status": "blocked",
                            "task_success": None,
                            "schema_compliance": None,
                            "factuality": None,
                            "human_adoption": None,
                            "badcase": False,
                            "badcase_rate": None,
                            "latency_ms": (time.perf_counter() - started) * 1000,
                            "token_usage": 0,
                            "token_cost_usd": 0.0,
                            "schema_note": "not scored: provider quota exhausted",
                            "judge": None,
                            "failure": failure,
                        }
                    )
                    break
                expected_failure = expected.get("task_success") is False
                was_badcase = not expected_failure
                if captured_badcases:
                    was_badcase = True
            latency_ms = (time.perf_counter() - started) * 1000
            judge_tokens = 0
            judge: JudgeVerdict | None = None
            if output_model_instance is not None:
                try:
                    judge, judge_tokens = await self._judge(
                        skill_name=skill_name,
                        input_data=case["input"],
                        evidence=case,
                        output=output_model_instance.model_dump(mode="json", by_alias=True),
                    )
                except Exception as exc:
                    failure = failure or f"JudgeError: {type(exc).__name__}: {exc}"
                    blocked_reason = str(exc)
                    detail_rows.append(
                        {
                            "case_id": case["case_id"],
                            "category": case.get("category", "unspecified"),
                            "status": "blocked",
                            "task_success": None,
                            "schema_compliance": None,
                            "factuality": None,
                            "human_adoption": None,
                            "badcase": False,
                            "badcase_rate": None,
                            "latency_ms": latency_ms,
                            "token_usage": int(getattr(output_model_instance, "token_usage", 0) or 0),
                            "token_cost_usd": 0.0,
                            "schema_note": "schema validated; judge unavailable",
                            "judge": None,
                            "failure": failure,
                        }
                    )
                    break
                    logger.warning("Judge unavailable for %s/%s: %s", skill_name, case.get("case_id"), exc)

            expected_success = bool(expected.get("task_success", True))
            if output_model_instance is None:
                task_success = float(not expected_success)
                schema_compliance: float | None = None
                factuality: float | None = None
                adoption: float | None = (
                    float(not bool(expected.get("human_adoption", False)))
                    if "human_adoption" in expected
                    else None
                )
                schema_note = "not applicable; expected input rejection"
            else:
                task_success = judge.task_success if judge and expected_success else 0.0
                schema_compliance = 1.0
                factuality = judge.factuality if judge else 0.0
                expected_adoption = expected.get("human_adoption")
                if expected_adoption is None:
                    adoption = None
                elif judge is None:
                    adoption = 0.0
                else:
                    adoption = float((judge.human_adoption >= 0.5) == bool(expected_adoption))
                schema_note = "Pydantic output model validation passed"

            skill_tokens = int(getattr(output_model_instance, "token_usage", 0) or 0)
            total_tokens = skill_tokens + judge_tokens
            token_cost = total_tokens / 1000 * settings.llm_cost_per_1k_tokens_usd
            row = {
                "case_id": case["case_id"],
                "category": case.get("category", "unspecified"),
                "task_success": task_success,
                "schema_compliance": schema_compliance,
                "factuality": factuality,
                "human_adoption": adoption,
                "badcase": was_badcase,
                "badcase_rate": float(was_badcase),
                "latency_ms": latency_ms,
                "token_usage": total_tokens,
                "token_cost_usd": token_cost,
                "schema_note": schema_note,
                "judge": judge.model_dump() if judge else None,
                "failure": failure,
            }
            detail_rows.append(row)
            if was_badcase and persist_badcases:
                persisted = await self._persist_badcase(skill_name, case, failure or "Unexpected evaluation failure")
                badcase_written += int(persisted)

        summary = scorecard(
            detail_rows,
            token_price_configured=settings.llm_cost_per_1k_tokens_usd > 0,
            blocked_reason=blocked_reason,
        )
        result = {
            "skill_name": skill_name,
            "prompt_version": prompt_version,
            "dataset": str(dataset_path or DATASET_DIR / f"{skill_name}.jsonl"),
            "created_at": datetime.now(timezone.utc).isoformat(),
            "badcase_memory_written": badcase_written,
            "run_status": "blocked" if blocked_reason else "completed",
            "blocked_reason": blocked_reason,
            "unrun_cases": len(cases) - len(detail_rows),
            "summary": summary,
            "cases": detail_rows,
        }
        if write_reports:
            result["reports"] = write_reports_for_result(result, self._report_dir)
        return result


def _metric_table(summary: dict[str, Any]) -> str:
    metrics = summary["metrics"]
    rows = []
    for name, rule in QUALITY_RULES.items():
        value = metrics.get(name)
        status = "N/A" if value is None else ("PASS" if summary["quality_checks"][name] else "FAIL")
        shown = "N/A" if value is None else f"{value:.2%}"
        threshold = f"{rule.direction} {rule.threshold:.0%}"
        rows.append(f"| {name} | {shown} | {threshold} | {status} |")
    for name, unit in (("latency_ms_p95", "ms"), ("token_cost_usd_avg", "USD")):
        value = metrics[name]
        shown = "N/A" if value is None else f"{value:.4f} {unit}"
        rows.append(f"| {name} | {shown} | tiered P0/P1 | See gates |")
    return "\n".join(rows)


def render_markdown(result: dict[str, Any]) -> str:
    """Render aggregate scorecard and per-case decisions as Markdown."""

    summary = result["summary"]
    p0 = summary["tiers"]["P0"]
    p1 = summary["tiers"]["P1"]
    quality_status = (
        "BLOCKED / NOT SCORED"
        if summary["quality_pass"] is None
        else ("PASS" if summary["quality_pass"] else "FAIL")
    )
    def score_text(row: dict[str, Any], metric: str) -> str:
        value = row.get(metric)
        return "N/A" if value is None else f"{value:.0%}"

    case_table = "\n".join(
        f"| {row['case_id']} | {row['category']} | {score_text(row, 'task_success')} | "
        f"{score_text(row, 'schema_compliance')} | {score_text(row, 'factuality')} | "
        f"{score_text(row, 'human_adoption')} | {'yes' if row['badcase'] else 'no'} | {row['latency_ms']:.0f} |"
        for row in result["cases"]
    )
    cost_note = "Configured" if summary["token_price_configured"] else "Not configured; P0/P1 cost gates are blocked"
    return f"""# Skill Evaluation Report

- **Skill:** `{result['skill_name']}`
- **Prompt version:** `{result['prompt_version']}`
- **Dataset:** `{result['dataset']}`
- **Cases:** {summary['case_count']}
- **Run status:** {result.get('run_status', 'completed')}
- **Unrun cases:** {result.get('unrun_cases', 0)}
- **Blocked reason:** {result.get('blocked_reason') or 'none'}
- **Generated:** {result['created_at']}
- **Badcases returned to badcase_memory:** {result['badcase_memory_written']}
- **Token pricing:** {cost_note}

## Six-dimension scorecard

| Metric | Score | Threshold | Result |
| --- | ---: | --- | --- |
{_metric_table(summary)}

## P0 / P1 gates

| Tier | Status | Pass |
| --- | --- | --- |
| P0 | {p0['status']} | {'yes' if p0['passed'] else 'no'} |
| P1 | {p1['status']} | {'yes' if p1['passed'] else 'no'} |

Quality gates: **{quality_status}**. P0 includes all quality thresholds plus configured P0 latency and token-cost thresholds.

## Case results

| Case | Category | Task | Schema | Factuality | Human adoption agreement | Badcase | Latency ms |
| --- | --- | ---: | ---: | ---: | ---: | --- | ---: |
{case_table}
"""


def write_reports_for_result(result: dict[str, Any], report_dir: Path) -> dict[str, str]:
    """Write self-contained Markdown and HTML artifacts."""

    report_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    stem = f"{result['skill_name']}-{result['prompt_version']}-{stamp}"
    markdown_path = report_dir / f"{stem}.md"
    html_path = report_dir / f"{stem}.html"
    markdown = render_markdown(result)
    detail_html = "".join(
        "<tr>" + "".join(
            f"<td>{html.escape(str(row.get(key) if row.get(key) is not None else 'N/A'))}</td>"
            for key in ("case_id", "category", "task_success", "schema_compliance", "factuality", "human_adoption", "badcase", "latency_ms", "token_usage", "failure")
        ) + "</tr>"
        for row in result["cases"]
    )
    html_body = f"""<!doctype html><html lang="en"><meta charset="utf-8">
<title>{html.escape(result['skill_name'])} evaluation</title>
<style>body{{font:15px system-ui;margin:2rem;max-width:1100px}}table{{border-collapse:collapse;width:100%}}th,td{{border:1px solid #ccc;padding:.5rem;text-align:left}}th{{background:#f3f5f7}}.gate{{font-weight:bold}}</style>
<h1>Skill Evaluation Report: {html.escape(result['skill_name'])}</h1>
<p>Prompt: {html.escape(result['prompt_version'])} · Cases: {result['summary']['case_count']} · P0: <span class="gate">{html.escape(result['summary']['tiers']['P0']['status'])}</span></p>
<h2>Aggregate metrics</h2><pre>{html.escape(json.dumps(result['summary'], ensure_ascii=False, indent=2))}</pre>
<h2>Case results</h2><table><thead><tr><th>Case</th><th>Category</th><th>Task</th><th>Schema</th><th>Factuality</th><th>Human adoption</th><th>Badcase</th><th>Latency ms</th><th>Tokens</th><th>Error</th></tr></thead><tbody>{detail_html}</tbody></table></html>"""
    markdown_path.write_text(markdown, encoding="utf-8")
    html_path.write_text(html_body, encoding="utf-8")
    return {"markdown": str(markdown_path), "html": str(html_path)}


async def run_ab_comparison(
    skill_name: str,
    versions: list[str],
    *,
    runner: EvaluationRunner,
    persist_badcases: bool = True,
) -> dict[str, Any]:
    """Run the same benchmark across prompt versions and compare scores."""

    if len(versions) < 2 or len(set(versions)) != len(versions):
        raise ValueError("Prompt A/B comparison needs at least two unique versions")
    results = []
    for version in versions:
        result = await runner.run(
            skill_name,
            prompt_version=version,
            persist_badcases=persist_badcases,
            write_reports=False,
        )
        results.append(result)
        if result.get("run_status") == "blocked":
            break
    comparison = {
        "skill_name": skill_name,
        "versions": versions,
        "winner": next(
            (row["prompt_version"] for row in results if row["summary"]["quality_pass"] is True),
            None,
        ),
        "run_status": "blocked" if any(row.get("run_status") == "blocked" for row in results) else "completed",
        "results": results,
    }
    runner._report_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = runner._report_dir / f"{skill_name}-ab-{stamp}.md"
    lines = [f"# Prompt A/B Report: {skill_name}", "", f"Winner: `{comparison['winner'] or 'none met quality gates'}`", "", "| Version | Quality | Factuality | P0 | P1 |", "| --- | --- | ---: | --- | --- |"]
    for result in results:
        summary = result["summary"]
        lines.append(
            f"| {result['prompt_version']} | "
            f"{'BLOCKED' if summary['quality_pass'] is None else ('PASS' if summary['quality_pass'] else 'FAIL')} | "
            f"{summary['metrics']['factuality'] or 0:.2%} | {summary['tiers']['P0']['status']} | {summary['tiers']['P1']['status']} |"
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    comparison["report"] = str(path)
    return comparison


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate a Growth Agent Skill")
    parser.add_argument("--skill", required=True, choices=sorted(SKILL_REGISTRY))
    parser.add_argument("--prompt-version", default="v1")
    parser.add_argument("--compare-prompt-versions", help="Comma-separated prompt versions, e.g. v1,v2")
    parser.add_argument("--dataset", type=Path)
    parser.add_argument("--no-badcase-persist", action="store_true")
    return parser.parse_args()


async def _cli() -> None:
    args = _parse_args()
    runner = EvaluationRunner()
    if args.compare_prompt_versions:
        versions = [version.strip() for version in args.compare_prompt_versions.split(",") if version.strip()]
        result = await run_ab_comparison(
            args.skill,
            versions,
            runner=runner,
            persist_badcases=not args.no_badcase_persist,
        )
    else:
        result = await runner.run(
            args.skill,
            prompt_version=args.prompt_version,
            dataset_path=args.dataset,
            persist_badcases=not args.no_badcase_persist,
        )
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(_cli())
