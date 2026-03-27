from __future__ import annotations

from pydantic import BaseModel


class AgentRunRequest(BaseModel):
    input: str
    agent_name: str = "default"
    context: dict | None = None


class AgentRunResponse(BaseModel):
    answer: str
    events: list[dict]
    iterations: int


class AgentInfo(BaseModel):
    name: str
    description: str
    tools: list[str]


class OrchestrationRequest(BaseModel):
    goal: str
    mode: str = "pipeline"  # "pipeline" or "supervisor"


class OrchestrationResponse(BaseModel):
    final_output: str
    events: list[dict]
    agent_outputs: dict[str, str]


# ── Workflow schemas ───────────────────────────────────────

class WorkflowCreate(BaseModel):
    name: str
    description: str = ""
    definition: dict


class WorkflowUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    definition: dict | None = None


class WorkflowOut(BaseModel):
    id: str
    name: str
    description: str
    definition: dict
    created_at: str
    updated_at: str

    model_config = {"from_attributes": True}


class WorkflowRunRequest(BaseModel):
    input: str


class WorkflowRunResponse(BaseModel):
    run_id: str
    final_output: str
    events: list[dict]
    node_outputs: dict[str, str]


# ── Task schemas ──────────────────────────────────────────

class TaskSubmitRequest(BaseModel):
    goal: str


class TaskOut(BaseModel):
    id: str
    goal: str
    status: str
    plan: list[dict] | None = None
    step_results: list[dict] | None = None
    final_output: str | None = None
    events: list[dict] | None = None
    created_at: str

    model_config = {"from_attributes": True}


class TaskRunResponse(BaseModel):
    id: str
    goal: str
    final_output: str
    plan: list[dict]
    step_results: list[dict]
    events: list[dict]
