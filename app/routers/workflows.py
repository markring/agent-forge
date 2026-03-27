from __future__ import annotations

import uuid
from dataclasses import asdict
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.llm import LLMProvider, create_provider
from app.database import get_session
from app.engines.workflow import WorkflowEngine
from app.models.db import Workflow, WorkflowRun
from app.models.schemas import (
    WorkflowCreate,
    WorkflowOut,
    WorkflowRunRequest,
    WorkflowRunResponse,
    WorkflowUpdate,
)

router = APIRouter(prefix="/api/workflows", tags=["workflows"])


def _create_llm() -> LLMProvider:
    if settings.llm_provider == "openai":
        return create_provider("openai", api_key=settings.openai_api_key, model=settings.openai_model)
    return create_provider(
        "anthropic", api_key=settings.anthropic_api_key, model=settings.anthropic_model
    )


def _format_dt(dt: datetime) -> str:
    return dt.isoformat() if dt else ""


@router.get("", response_model=list[WorkflowOut])
async def list_workflows(session: AsyncSession = Depends(get_session)) -> list[WorkflowOut]:
    result = await session.execute(select(Workflow).order_by(Workflow.created_at.desc()))
    workflows = result.scalars().all()
    return [
        WorkflowOut(
            id=w.id,
            name=w.name,
            description=w.description,
            definition=w.definition,
            created_at=_format_dt(w.created_at),
            updated_at=_format_dt(w.updated_at),
        )
        for w in workflows
    ]


@router.get("/{workflow_id}", response_model=WorkflowOut)
async def get_workflow(
    workflow_id: str, session: AsyncSession = Depends(get_session)
) -> WorkflowOut:
    result = await session.execute(select(Workflow).where(Workflow.id == workflow_id))
    workflow = result.scalar_one_or_none()
    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")
    return WorkflowOut(
        id=workflow.id,
        name=workflow.name,
        description=workflow.description,
        definition=workflow.definition,
        created_at=_format_dt(workflow.created_at),
        updated_at=_format_dt(workflow.updated_at),
    )


@router.post("", response_model=WorkflowOut, status_code=201)
async def create_workflow(
    body: WorkflowCreate, session: AsyncSession = Depends(get_session)
) -> WorkflowOut:
    workflow = Workflow(
        id=str(uuid.uuid4()),
        name=body.name,
        description=body.description,
        definition=body.definition,
    )
    session.add(workflow)
    await session.commit()
    await session.refresh(workflow)
    return WorkflowOut(
        id=workflow.id,
        name=workflow.name,
        description=workflow.description,
        definition=workflow.definition,
        created_at=_format_dt(workflow.created_at),
        updated_at=_format_dt(workflow.updated_at),
    )


@router.put("/{workflow_id}", response_model=WorkflowOut)
async def update_workflow(
    workflow_id: str,
    body: WorkflowUpdate,
    session: AsyncSession = Depends(get_session),
) -> WorkflowOut:
    result = await session.execute(select(Workflow).where(Workflow.id == workflow_id))
    workflow = result.scalar_one_or_none()
    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")

    if body.name is not None:
        workflow.name = body.name
    if body.description is not None:
        workflow.description = body.description
    if body.definition is not None:
        workflow.definition = body.definition
    workflow.updated_at = datetime.now(timezone.utc)

    await session.commit()
    await session.refresh(workflow)
    return WorkflowOut(
        id=workflow.id,
        name=workflow.name,
        description=workflow.description,
        definition=workflow.definition,
        created_at=_format_dt(workflow.created_at),
        updated_at=_format_dt(workflow.updated_at),
    )


@router.delete("/{workflow_id}", status_code=204)
async def delete_workflow(
    workflow_id: str, session: AsyncSession = Depends(get_session)
) -> None:
    result = await session.execute(select(Workflow).where(Workflow.id == workflow_id))
    workflow = result.scalar_one_or_none()
    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")
    await session.delete(workflow)
    await session.commit()


@router.post("/{workflow_id}/run", response_model=WorkflowRunResponse)
async def run_workflow(
    workflow_id: str,
    body: WorkflowRunRequest,
    session: AsyncSession = Depends(get_session),
) -> WorkflowRunResponse:
    result = await session.execute(select(Workflow).where(Workflow.id == workflow_id))
    workflow = result.scalar_one_or_none()
    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")

    llm = _create_llm()
    engine = WorkflowEngine(llm)

    run = WorkflowRun(
        id=str(uuid.uuid4()),
        workflow_id=workflow_id,
        input=body.input,
        status="running",
    )
    session.add(run)
    await session.commit()

    try:
        wf_result = await engine.execute(workflow.definition, body.input)
        run.status = "completed" if wf_result.success else "failed"
        run.result = {"final_output": wf_result.final_output, "node_outputs": wf_result.node_outputs}
        run.events = [asdict(e) for e in wf_result.events]
        run.completed_at = datetime.now(timezone.utc)
        await session.commit()

        return WorkflowRunResponse(
            run_id=run.id,
            final_output=wf_result.final_output,
            events=[asdict(e) for e in wf_result.events],
            node_outputs=wf_result.node_outputs,
        )
    except Exception as e:
        run.status = "failed"
        run.result = {"error": str(e)}
        run.completed_at = datetime.now(timezone.utc)
        await session.commit()
        raise HTTPException(status_code=500, detail=str(e))
