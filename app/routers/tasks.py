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
from app.engines.task_decomposer import TaskDecomposer
from app.models.db import TaskGoal
from app.models.schemas import TaskOut, TaskRunResponse, TaskSubmitRequest

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


def _create_llm() -> LLMProvider:
    if settings.llm_provider == "openai":
        return create_provider("openai", api_key=settings.openai_api_key, model=settings.openai_model)
    return create_provider(
        "anthropic", api_key=settings.anthropic_api_key, model=settings.anthropic_model
    )


def _format_dt(dt: datetime) -> str:
    return dt.isoformat() if dt else ""


@router.get("", response_model=list[TaskOut])
async def list_tasks(session: AsyncSession = Depends(get_session)) -> list[TaskOut]:
    result = await session.execute(select(TaskGoal).order_by(TaskGoal.created_at.desc()).limit(20))
    tasks = result.scalars().all()
    return [
        TaskOut(
            id=t.id,
            goal=t.goal,
            status=t.status,
            plan=t.plan,
            step_results=t.step_results,
            final_output=t.final_output,
            events=t.events,
            created_at=_format_dt(t.created_at),
        )
        for t in tasks
    ]


@router.get("/{task_id}", response_model=TaskOut)
async def get_task(task_id: str, session: AsyncSession = Depends(get_session)) -> TaskOut:
    result = await session.execute(select(TaskGoal).where(TaskGoal.id == task_id))
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return TaskOut(
        id=task.id,
        goal=task.goal,
        status=task.status,
        plan=task.plan,
        step_results=task.step_results,
        final_output=task.final_output,
        events=task.events,
        created_at=_format_dt(task.created_at),
    )


@router.post("", response_model=TaskRunResponse)
async def submit_task(
    body: TaskSubmitRequest, session: AsyncSession = Depends(get_session)
) -> TaskRunResponse:
    task = TaskGoal(
        id=str(uuid.uuid4()),
        goal=body.goal,
        status="planning",
    )
    session.add(task)
    await session.commit()

    llm = _create_llm()
    decomposer = TaskDecomposer(llm)

    try:
        result = await decomposer.run(body.goal)

        task.status = "completed" if result.success else "failed"
        task.plan = [s.__dict__ for s in result.plan]
        task.step_results = [asdict(r) for r in result.step_results]
        task.final_output = result.final_output
        task.events = [asdict(e) for e in result.events]
        task.completed_at = datetime.now(timezone.utc)
        await session.commit()

        return TaskRunResponse(
            id=task.id,
            goal=body.goal,
            final_output=result.final_output,
            plan=[s.__dict__ for s in result.plan],
            step_results=[asdict(r) for r in result.step_results],
            events=[asdict(e) for e in result.events],
        )
    except Exception as e:
        task.status = "failed"
        task.final_output = str(e)
        task.completed_at = datetime.now(timezone.utc)
        await session.commit()
        raise HTTPException(status_code=500, detail=str(e))
