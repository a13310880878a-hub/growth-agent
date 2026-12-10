"""Node factories for the material growth workflow."""

from __future__ import annotations

import inspect
import time
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

from langgraph.types import interrupt

from app.orchestrator.hitl import request_review, validate_review_response
from app.orchestrator.state import GraphState, NodeMetric

SkillCallable = Callable[[dict[str, Any]], dict[str, Any] | Awaitable[dict[str, Any]]]
SkillRegistry = Mapping[str, SkillCallable]
SnapshotWriter = Callable[[GraphState], Awaitable[None]]

SKILL_FOR_NODE = {
    "material_generate": "material_generate",
    "ab_test_plan": "ab_test_plan",
    "data_collect": "attribution",
    "creator_review": "creator_review",
    "settlement": "settlement",
    "report": "weekly_report",
}


async def _invoke_skill(runner: SkillCallable, context: dict[str, Any]) -> dict[str, Any]:
    result = runner(context)
    if inspect.isawaitable(result):
        result = await result
    if not isinstance(result, dict):
        raise TypeError("Skill result must be a dictionary")
    return result


def _token_count(result: dict[str, Any]) -> int:
    usage = result.get("token_usage", result.get("usage", {}))
    if isinstance(usage, int):
        return usage
    if isinstance(usage, dict):
        return int(usage.get("total_tokens", usage.get("total", 0)) or 0)
    return 0


def create_skill_node(
    node_name: str,
    skill_name: str,
    skill_registry: SkillRegistry,
    snapshot_writer: SnapshotWriter | None = None,
) -> Callable[[GraphState], Awaitable[dict[str, Any]]]:
    """Build an async state-only node that invokes one registered Skill."""

    async def node(state: GraphState) -> dict[str, Any]:
        started = time.perf_counter()
        policy = state.get("error_policies", {}).get(
            node_name, {"strategy": "retry", "max_attempts": 2, "on_exhausted": "human"}
        )
        strategy = policy.get("strategy", "retry")
        max_attempts = max(1, int(policy.get("max_attempts", 2)))
        attempts = 0
        errors = list(state.get("errors", []))
        while True:
            attempts += 1
            try:
                if skill_name not in skill_registry:
                    raise RuntimeError(f"Skill is not configured: {skill_name}")
                context = {
                    "run_id": state["run_id"],
                    "tenant_id": state["tenant_id"],
                    "task_context": state["task_context"],
                    "artifacts": state["artifacts"],
                }
                result = await _invoke_skill(skill_registry[skill_name], context)
                artifact = result.get("data", result)
                artifacts = {**state["artifacts"], node_name: artifact}
                metric: NodeMetric = {
                    "duration_ms": round((time.perf_counter() - started) * 1000, 3),
                    "token_count": _token_count(result),
                    "attempts": attempts,
                    "status": "completed",
                }
                update = {
                    "artifacts": artifacts,
                    "node_status": {**state["node_status"], node_name: "completed"},
                    "node_metrics": {**state["node_metrics"], node_name: metric},
                    "current_node": node_name,
                    "hitl_pending": None,
                    "errors": errors,
                }
                if snapshot_writer:
                    await snapshot_writer({**state, **update})
                return update
            except Exception as exc:
                errors.append({"node": node_name, "error_type": type(exc).__name__, "message": str(exc)})
                exhausted = strategy != "retry" or attempts >= max_attempts
                if not exhausted:
                    continue
                fallback = policy.get("on_exhausted", "human") if strategy == "retry" else strategy
                if fallback == "skip":
                    metric = {
                        "duration_ms": round((time.perf_counter() - started) * 1000, 3),
                        "token_count": 0,
                        "attempts": attempts,
                        "status": "skipped",
                    }
                    update = {
                        "node_status": {**state["node_status"], node_name: "skipped"},
                        "node_metrics": {**state["node_metrics"], node_name: metric},
                        "current_node": node_name,
                        "errors": errors,
                    }
                    if snapshot_writer:
                        await snapshot_writer({**state, **update})
                    return update
                if fallback != "human":
                    raise ValueError(f"Unsupported error policy {fallback!r} for {node_name}") from exc
                state_with_pending = {
                    **state,
                    "current_node": "node_failure_review",
                    "hitl_pending": {"node": "node_failure_review", "failed_node": node_name},
                    "errors": errors,
                }
                response = interrupt(
                    {
                        "node": "node_failure_review",
                        "failed_node": node_name,
                        "error_type": type(exc).__name__,
                        "message": str(exc),
                        "allowed_actions": ["retry", "skip"],
                    }
                )
                action, _payload = validate_review_response("node_failure_review", response)
                if action == "retry":
                    state = state_with_pending
                    strategy = "retry"
                    max_attempts = max_attempts + int(policy.get("human_retry_limit", 1))
                    continue
                metric = {
                    "duration_ms": round((time.perf_counter() - started) * 1000, 3),
                    "token_count": 0,
                    "attempts": attempts,
                    "status": "skipped",
                }
                update = {
                    "node_status": {**state["node_status"], node_name: "skipped"},
                    "node_metrics": {**state["node_metrics"], node_name: metric},
                    "current_node": node_name,
                    "hitl_pending": None,
                    "errors": errors,
                }
                if snapshot_writer:
                    await snapshot_writer({**state, **update})
                return update

    node.__name__ = node_name
    return node


def create_creative_review_node(
    snapshot_writer: SnapshotWriter | None = None,
) -> Callable[[GraphState], Awaitable[dict[str, Any]]]:
    """Create the creative approval interrupt node."""

    async def hitl_creative_review(state: GraphState) -> dict[str, Any]:
        started = time.perf_counter()
        response = request_review(
            state,
            node="hitl_creative_review",
            prompt="Review generated creative: approve, reject with feedback, or edit the creative.",
        )
        action, payload = validate_review_response("hitl_creative_review", response)
        artifacts = dict(state["artifacts"])
        artifacts["creative_review_decision"] = {
            "action": action,
            "payload": payload,
        }
        if action == "edit":
            artifacts["creative_review_edits"] = payload
        elif action == "reject":
            artifacts["creative_rejection"] = payload
        update = {
            "artifacts": artifacts,
            "node_status": {**state["node_status"], "hitl_creative_review": action},
            "current_node": "hitl_creative_review",
            "hitl_pending": None,
            "creative_revisions": state.get("creative_revisions", 0) + (action == "reject"),
            "node_metrics": {
                **state["node_metrics"],
                "hitl_creative_review": {
                    "duration_ms": round((time.perf_counter() - started) * 1000, 3),
                    "token_count": 0,
                    "attempts": 1,
                    "status": action,
                },
            },
        }
        if snapshot_writer:
            await snapshot_writer({**state, **update})
        return update

    return hitl_creative_review


def create_budget_review_node(
    snapshot_writer: SnapshotWriter | None = None,
) -> Callable[[GraphState], Awaitable[dict[str, Any]]]:
    """Create the conditional budget approval interrupt node."""

    async def hitl_budget_adjust(state: GraphState) -> dict[str, Any]:
        started = time.perf_counter()
        recommendation = state["artifacts"].get("data_collect", {}).get("budget_recommendation", {})
        response = request_review(
            state,
            node="hitl_budget_adjust",
            prompt="Attribution suggests a budget increase. Approve, reject, or edit the recommendation.",
        )
        action, payload = validate_review_response("hitl_budget_adjust", response)
        decision = {
            "action": action,
            "payload": payload,
            "recommendation": recommendation,
        }
        update = {
            "artifacts": {**state["artifacts"], "budget_review": decision},
            "node_status": {**state["node_status"], "hitl_budget_adjust": action},
            "current_node": "hitl_budget_adjust",
            "hitl_pending": None,
            "node_metrics": {
                **state["node_metrics"],
                "hitl_budget_adjust": {
                    "duration_ms": round((time.perf_counter() - started) * 1000, 3),
                    "token_count": 0,
                    "attempts": 1,
                    "status": action,
                },
            },
        }
        if snapshot_writer:
            await snapshot_writer({**state, **update})
        return update

    return hitl_budget_adjust
