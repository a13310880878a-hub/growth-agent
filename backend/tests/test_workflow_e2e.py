"""End-to-end material growth loop test with two human pauses."""

from __future__ import annotations

from typing import Any

import pytest
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from app.orchestrator.graph import create_material_growth_graph
from app.orchestrator.state import initial_state


@pytest.mark.asyncio
async def test_material_growth_loop_resumes_both_hitl_nodes() -> None:
    calls: list[str] = []

    def mock_skill(name: str):
        async def run(_context: dict[str, Any]) -> dict[str, Any]:
            calls.append(name)
            if name == "attribution":
                return {
                    "data": {
                        "metrics": {"roi": 1.4},
                        "budget_recommendation": {
                            "increase": True,
                            "current_budget": 100,
                            "recommended_budget": 120,
                        },
                    },
                    "token_usage": {"total_tokens": 12},
                }
            return {"data": {"skill": name, "ok": True}, "token_usage": {"total_tokens": 3}}

        return run

    skill_registry = {
        name: mock_skill(name)
        for name in (
            "material_generate",
            "ab_test_plan",
            "attribution",
            "creator_review",
            "settlement",
            "weekly_report",
        )
    }
    graph = create_material_growth_graph(
        checkpointer=MemorySaver(),
        skill_registry=skill_registry,
    )
    config = {"configurable": {"thread_id": "e2e-workflow-1"}}

    paused = await graph.ainvoke(
        initial_state(run_id="e2e-workflow-1", tenant_id=7, task_context={"campaign_id": 11}),
        config,
    )
    assert paused["__interrupt__"][0].value["node"] == "hitl_creative_review"

    paused = await graph.ainvoke(
        Command(resume={"action": "approve", "payload": {"reviewer": "qa"}}),
        config,
    )
    assert paused["__interrupt__"][0].value["node"] == "hitl_budget_adjust"

    completed = await graph.ainvoke(
        Command(resume={"action": "approve", "payload": {"approved_budget": 120}}),
        config,
    )

    assert calls == [
        "material_generate",
        "ab_test_plan",
        "attribution",
        "creator_review",
        "settlement",
        "weekly_report",
    ]
    assert completed["artifacts"]["budget_review"]["action"] == "approve"
    assert completed["node_status"]["hitl_creative_review"] == "approve"
    assert completed["node_status"]["hitl_budget_adjust"] == "approve"
    assert completed["node_metrics"]["data_collect"]["token_count"] == 12
