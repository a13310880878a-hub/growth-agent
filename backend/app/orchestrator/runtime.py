"""Workflow execution, persistence, and resume services."""

from __future__ import annotations

import asyncio
from contextlib import AsyncExitStack
from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.types import Command
from app.db.models import WorkflowRun
from app.db.session import AsyncSessionLocal
from app.memory.short_term import (
    configure_short_term_memory,
    get_thread_state,
    postgres_checkpointer,
)
from app.orchestrator.graph import create_material_growth_graph
from app.orchestrator.nodes import SnapshotWriter, SkillRegistry
from app.orchestrator.state import GraphState, initial_state

_graph: Any | None = None
_exit_stack: AsyncExitStack | None = None
_run_locks: dict[str, asyncio.Lock] = {}


async def persist_workflow_state(state: GraphState) -> None:
    """Persist node status, current node, timings, and tokens to WorkflowRun."""

    try:
        run_id = int(state["run_id"])
    except (KeyError, ValueError):
        return
    async with AsyncSessionLocal() as session:
        run = await session.get(WorkflowRun, run_id)
        if run is None:
            return
        serialized = dict(state)
        serialized["messages"] = [
            message.model_dump() if hasattr(message, "model_dump") else message
            for message in state.get("messages", [])
        ]
        run.current_node = state.get("current_node")
        run.state = serialized
        run.status = state.get("status", "running")
        await session.commit()


async def initialize_workflow_runtime(
    *,
    checkpointer: BaseCheckpointSaver | None = None,
    skill_registry: SkillRegistry | None = None,
    snapshot_writer: SnapshotWriter | None = None,
) -> None:
    """Initialize a persistent Postgres-backed graph for API use."""

    global _graph, _exit_stack
    if checkpointer is None:
        _exit_stack = AsyncExitStack()
        saver = await _exit_stack.enter_async_context(postgres_checkpointer())
    else:
        saver = checkpointer
    _graph = create_material_growth_graph(
        checkpointer=saver,
        skill_registry=skill_registry,
        snapshot_writer=snapshot_writer or persist_workflow_state,
    )
    configure_short_term_memory(saver, _graph)


async def close_workflow_runtime() -> None:
    """Close the database checkpointer on application shutdown."""

    global _graph, _exit_stack
    _graph = None
    if _exit_stack is not None:
        await _exit_stack.aclose()
        _exit_stack = None


def _require_graph() -> Any:
    if _graph is None:
        raise RuntimeError("Workflow runtime is not initialized")
    return _graph


def _config(run_id: str) -> dict[str, Any]:
    return {"configurable": {"thread_id": str(run_id)}}


def _current_interrupt(snapshot: dict[str, Any] | None) -> dict[str, Any] | None:
    if not snapshot:
        return None
    for task in snapshot.get("tasks", []):
        if task.get("interrupts"):
            return task["interrupts"][0]
    return None


async def _save_final_state(run_id: str, result: dict[str, Any]) -> dict[str, Any]:
    snapshot = await get_thread_state(run_id)
    values = snapshot.get("values", {}) if snapshot else result
    pending = _current_interrupt(snapshot)
    status = "waiting_for_human" if pending else values.get("status", "completed")
    if not pending and status in {"pending", "running"}:
        status = "completed"
    current_node = pending.get("node") if pending else values.get("current_node")
    values = {**values, "status": status, "current_node": current_node, "hitl_pending": pending}
    try:
        workflow_id = int(run_id)
    except ValueError:
        return {"run_id": run_id, "status": status, "current_node": current_node, "state": values}
    async with AsyncSessionLocal() as session:
        run = await session.get(WorkflowRun, workflow_id)
        if run:
            run.status = status
            run.current_node = current_node
            run.state = values
            await session.commit()
    return {"run_id": run_id, "status": status, "current_node": current_node, "state": values}


async def start_workflow(
    *, tenant_id: int, task_context: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Create a WorkflowRun row and begin material_growth_loop."""

    graph = _require_graph()
    async with AsyncSessionLocal() as session:
        run = WorkflowRun(
            tenant_id=tenant_id,
            graph_name="material_growth_loop",
            status="running",
            current_node="material_generate",
            state={},
        )
        session.add(run)
        await session.commit()
        await session.refresh(run)
        run_id = str(run.id)
    state = initial_state(run_id=run_id, tenant_id=tenant_id, task_context=task_context)
    await graph.ainvoke(state, _config(run_id))
    return await _save_final_state(run_id, state)


async def resume_workflow(run_id: str, action: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    """Resume a paused workflow with an approve, reject, edit, retry, or skip action."""

    graph = _require_graph()
    lock = _run_locks.setdefault(str(run_id), asyncio.Lock())
    async with lock:
        snapshot = await get_thread_state(run_id)
        pending = _current_interrupt(snapshot)
        if pending is None:
            raise ValueError(f"Workflow {run_id} has no pending human interrupt")
        node = pending.get("node")
        allowed = {
            "hitl_creative_review": {"approve", "reject", "edit"},
            "hitl_budget_adjust": {"approve", "reject", "edit"},
            "node_failure_review": {"retry", "skip"},
        }.get(node, set())
        if action not in allowed:
            raise ValueError(f"Action {action!r} is not allowed for {node}")
        try:
            workflow_id = int(run_id)
        except ValueError:
            workflow_id = None
        if workflow_id is not None:
            async with AsyncSessionLocal() as session:
                run = await session.get(WorkflowRun, workflow_id)
                if run:
                    run.status = "running"
                    await session.commit()
        result = await graph.ainvoke(
            Command(resume={"action": action, "payload": payload or {}}),
            _config(run_id),
        )
        return await _save_final_state(run_id, result)


async def get_workflow(run_id: str) -> dict[str, Any] | None:
    """Read current workflow status and state from WorkflowRun/checkpointer."""

    snapshot = await get_thread_state(run_id)
    try:
        workflow_id = int(run_id)
    except ValueError:
        workflow_id = None
    if workflow_id is not None:
        async with AsyncSessionLocal() as session:
            run = await session.get(WorkflowRun, workflow_id)
            if run is not None:
                values = snapshot.get("values", run.state) if snapshot else run.state
                pending = _current_interrupt(snapshot)
                return {
                    "run_id": str(run.id),
                    "tenant_id": run.tenant_id,
                    "graph_name": run.graph_name,
                    "status": "waiting_for_human" if pending else run.status,
                    "current_node": pending.get("node") if pending else run.current_node,
                    "state": values,
                    "pending_interrupt": pending,
                }
    if snapshot:
        values = snapshot.get("values", {})
        pending = _current_interrupt(snapshot)
        return {
            "run_id": str(run_id),
            "status": "waiting_for_human" if pending else values.get("status", "running"),
            "current_node": pending.get("node") if pending else values.get("current_node"),
            "state": values,
            "pending_interrupt": pending,
        }
    return None
