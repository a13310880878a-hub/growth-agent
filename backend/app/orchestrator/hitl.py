"""Human-in-the-loop pause helpers for workflow nodes."""

from __future__ import annotations

from typing import Any

from langgraph.types import interrupt

from app.orchestrator.state import GraphState


def request_review(state: GraphState, *, node: str, prompt: str) -> dict[str, Any]:
    """Pause the graph until a reviewer returns an action and optional payload."""

    pending = {
        "node": node,
        "prompt": prompt,
        "run_id": state["run_id"],
        "tenant_id": state["tenant_id"],
        "artifacts": state["artifacts"],
    }
    return interrupt(pending)


def validate_review_response(node: str, response: Any) -> tuple[str, dict[str, Any]]:
    """Validate a resumed HITL action and normalize its payload."""

    if not isinstance(response, dict):
        raise ValueError("HITL response must be an object")
    action = response.get("action")
    allowed = {
        "hitl_creative_review": {"approve", "reject", "edit"},
        "hitl_budget_adjust": {"approve", "reject", "edit"},
        "node_failure_review": {"retry", "skip"},
    }
    if action not in allowed.get(node, set()):
        raise ValueError(f"Invalid action {action!r} for {node}")
    payload = response.get("payload") or {}
    if not isinstance(payload, dict):
        raise ValueError("HITL payload must be an object")
    return action, payload
