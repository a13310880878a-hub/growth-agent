"""LangGraph definition for the material growth workflow."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph

from app.orchestrator.nodes import (
    SKILL_FOR_NODE,
    SkillCallable,
    SnapshotWriter,
    create_budget_review_node,
    create_creative_review_node,
    create_skill_node,
)
from app.orchestrator.state import GraphState

MATERIAL_GROWTH_LOOP = "material_growth_loop"
MAX_CREATIVE_REVISIONS = 3


def default_skill_registry() -> dict[str, SkillCallable]:
    """Provide explicit mock runners until production Skills are registered."""

    def make_mock(skill_name: str) -> SkillCallable:
        async def run(context: dict[str, Any]) -> dict[str, Any]:
            data: dict[str, Any] = {"mock": True, "skill": skill_name}
            task_context = context.get("task_context", {})
            if skill_name == "attribution" and task_context.get("mock_budget_increase"):
                data["budget_recommendation"] = {
                    "increase": True,
                    "current_budget": task_context.get("current_budget", 100),
                    "recommended_budget": task_context.get("recommended_budget", 120),
                }
            return {"data": data, "token_usage": {"total_tokens": 0}}

        return run

    return {skill_name: make_mock(skill_name) for skill_name in SKILL_FOR_NODE.values()}


def _budget_increase_recommended(state: GraphState) -> bool:
    result = state["artifacts"].get("data_collect", {})
    recommendation = result.get("budget_recommendation", {}) if isinstance(result, dict) else {}
    if recommendation.get("increase") is True:
        return True
    current = recommendation.get("current_budget")
    proposed = recommendation.get("recommended_budget")
    try:
        return current is not None and proposed is not None and float(proposed) > float(current)
    except (TypeError, ValueError):
        return False


def _creative_review_route(state: GraphState) -> str:
    if state["node_status"].get("hitl_creative_review") != "reject":
        return "ab_test_plan"
    max_revisions = int(state["task_context"].get("max_creative_revisions", MAX_CREATIVE_REVISIONS))
    if state.get("creative_revisions", 0) > max_revisions:
        return END
    return "material_generate"


def _budget_review_route(_state: GraphState) -> str:
    return "creator_review"


def create_material_growth_graph(
    *,
    checkpointer: BaseCheckpointSaver | None = None,
    skill_registry: Mapping[str, SkillCallable] | None = None,
    snapshot_writer: SnapshotWriter | None = None,
):
    """Build the graph, allowing tests and deployments to inject Skills/storage."""

    skills = skill_registry or default_skill_registry()
    builder = StateGraph(GraphState)

    for node_name, skill_name in SKILL_FOR_NODE.items():
        builder.add_node(
            node_name,
            create_skill_node(node_name, skill_name, skills, snapshot_writer),
        )
    builder.add_node("hitl_creative_review", create_creative_review_node(snapshot_writer))
    builder.add_node("hitl_budget_adjust", create_budget_review_node(snapshot_writer))

    builder.add_edge(START, "material_generate")
    builder.add_edge("material_generate", "hitl_creative_review")
    builder.add_conditional_edges(
        "hitl_creative_review",
        _creative_review_route,
        {"ab_test_plan": "ab_test_plan", "material_generate": "material_generate", END: END},
    )
    builder.add_edge("ab_test_plan", "data_collect")
    builder.add_conditional_edges(
        "data_collect",
        lambda state: "hitl_budget_adjust" if _budget_increase_recommended(state) else "creator_review",
        {"hitl_budget_adjust": "hitl_budget_adjust", "creator_review": "creator_review"},
    )
    builder.add_conditional_edges(
        "hitl_budget_adjust",
        _budget_review_route,
        {"creator_review": "creator_review"},
    )
    builder.add_edge("creator_review", "settlement")
    builder.add_edge("settlement", "report")
    builder.add_edge("report", END)
    return builder.compile(checkpointer=checkpointer, name=MATERIAL_GROWTH_LOOP)
