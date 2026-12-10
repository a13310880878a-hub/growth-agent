"""PostgreSQL-backed LangGraph checkpoint access for workflow state."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from app.core.config import settings

_checkpointer: AsyncPostgresSaver | None = None
_graph: Any | None = None


def _psycopg_url(database_url: str) -> str:
    """Convert an SQLAlchemy asyncpg URL to a psycopg-compatible URL."""

    return database_url.replace("postgresql+asyncpg://", "postgresql://", 1)


@asynccontextmanager
async def postgres_checkpointer() -> AsyncIterator[AsyncPostgresSaver]:
    """Open and initialize the PostgresSaver for application lifespan use."""

    async with AsyncPostgresSaver.from_conn_string(_psycopg_url(settings.database_url)) as saver:
        await saver.setup()
        yield saver


def configure_short_term_memory(checkpointer: AsyncPostgresSaver, graph: Any) -> None:
    """Register the application checkpointer and compiled graph."""

    global _checkpointer, _graph
    _checkpointer = checkpointer
    _graph = graph


def clear_short_term_memory() -> None:
    """Clear app references when the application shuts down."""

    global _checkpointer, _graph
    _checkpointer = None
    _graph = None


def get_checkpointer() -> AsyncPostgresSaver:
    """Return the lifespan-managed Postgres checkpointer."""

    if _checkpointer is None:
        raise RuntimeError("Workflow checkpointer is not initialized")
    return _checkpointer


async def get_thread_state(thread_id: str) -> dict[str, Any] | None:
    """Read a checkpointed thread snapshot, including pending interrupts."""

    if _graph is None:
        raise RuntimeError("Workflow graph is not initialized")
    snapshot = await _graph.aget_state({"configurable": {"thread_id": str(thread_id)}})
    if not snapshot or not snapshot.values:
        return None
    return {
        "values": snapshot.values,
        "next": list(snapshot.next),
        "tasks": [
            {"name": task.name, "interrupts": [interrupt.value for interrupt in task.interrupts]}
            for task in snapshot.tasks
        ],
    }


async def update_node_state(thread_id: str, values: dict[str, Any]) -> dict[str, Any]:
    """Apply a partial update to a persisted workflow thread."""

    if _graph is None:
        raise RuntimeError("Workflow graph is not initialized")
    config = {"configurable": {"thread_id": str(thread_id)}}
    await _graph.aupdate_state(config, values)
    return await get_thread_state(thread_id) or {}
