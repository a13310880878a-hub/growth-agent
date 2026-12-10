"""API routes for starting, inspecting, and resuming workflows."""

from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.db.models import WorkflowRun
from app.db.session import AsyncSessionLocal
from app.orchestrator.runtime import get_workflow, resume_workflow, start_workflow

router = APIRouter(prefix="/api/workflows", tags=["workflows"])


class StartWorkflowRequest(BaseModel):
    """Inputs required to create a material growth workflow run."""

    tenant_id: int = Field(gt=0)
    task_context: dict[str, Any] = Field(default_factory=dict)


class ResumeWorkflowRequest(BaseModel):
    """Human decision used to resume an interrupted graph node."""

    action: str
    payload: dict[str, Any] = Field(default_factory=dict)


@router.get("")
async def list_workflows(
    tenant_id: int = Query(gt=0), limit: int = Query(default=50, ge=1, le=200)
) -> dict[str, Any]:
    """List recent workflow runs scoped to a tenant."""

    async with AsyncSessionLocal() as session:
        runs = (
            await session.scalars(
                select(WorkflowRun)
                .where(WorkflowRun.tenant_id == tenant_id)
                .order_by(WorkflowRun.created_at.desc())
                .limit(limit)
            )
        ).all()
    return {
        "workflows": [
            {
                "run_id": str(run.id),
                "tenant_id": run.tenant_id,
                "graph_name": run.graph_name,
                "status": run.status,
                "current_node": run.current_node,
                "state": run.state,
                "created_at": run.created_at.isoformat() if run.created_at else None,
            }
            for run in runs
        ]
    }


@router.post("", status_code=202)
async def create_workflow(body: StartWorkflowRequest, request: Request) -> dict[str, Any]:
    """Create a run and execute until completion or the next HITL pause."""

    if body.tenant_id != request.state.tenant_id:
        raise HTTPException(status_code=403, detail="API key is not authorized for this tenant")
    return await start_workflow(tenant_id=body.tenant_id, task_context=body.task_context)


@router.get("/{run_id}")
async def read_workflow(run_id: str) -> dict[str, Any]:
    """Return the persisted workflow's current node, status, and state."""

    result = await get_workflow(run_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Workflow run not found")
    return result


@router.post("/{run_id}/resume")
async def resume_workflow_route(
    run_id: str, request: ResumeWorkflowRequest
) -> dict[str, Any]:
    """Resume a workflow paused at a human review interrupt."""

    try:
        return await resume_workflow(run_id, request.action, request.payload)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
