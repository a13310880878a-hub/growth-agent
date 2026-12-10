"""Typed graph state shared by every material growth workflow node."""

from __future__ import annotations

from typing import Annotated, Any, NotRequired, TypedDict

from langgraph.graph.message import add_messages
from langchain_core.messages import AnyMessage


class NodeMetric(TypedDict, total=False):
    """Timing, token, and retry data for one executed graph node."""

    duration_ms: float
    token_count: int
    attempts: int
    status: str


class GraphState(TypedDict):
    """Checkpointed context for a tenant's material growth workflow."""

    messages: Annotated[list[AnyMessage], add_messages]
    task_context: dict[str, Any]
    node_status: dict[str, str]
    artifacts: dict[str, Any]
    hitl_pending: dict[str, Any] | None
    run_id: str
    tenant_id: int
    current_node: str | None
    node_metrics: dict[str, NodeMetric]
    error_policies: NotRequired[dict[str, dict[str, Any]]]
    retry_counts: NotRequired[dict[str, int]]
    errors: NotRequired[list[dict[str, Any]]]
    creative_revisions: NotRequired[int]
    status: NotRequired[str]
    started_at: NotRequired[str]
    finished_at: NotRequired[str]


def initial_state(
    *, run_id: str, tenant_id: int, task_context: dict[str, Any] | None = None
) -> GraphState:
    """Create a clean initial state for the material growth loop."""

    return {
        "messages": [],
        "task_context": task_context or {},
        "node_status": {},
        "artifacts": {},
        "hitl_pending": None,
        "run_id": str(run_id),
        "tenant_id": tenant_id,
        "current_node": None,
        "node_metrics": {},
        "error_policies": (task_context or {}).get("error_policies", {}),
        "retry_counts": {},
        "errors": [],
        "creative_revisions": 0,
        "status": "pending",
    }
