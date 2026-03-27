from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, HTTPException

from app.core.agent import Agent
from app.core.llm import LLMProvider, create_provider
from app.config import settings
from app.models.schemas import (
    AgentInfo,
    AgentRunRequest,
    AgentRunResponse,
    OrchestrationRequest,
    OrchestrationResponse,
)
from app.agents.planner import create_planner
from app.agents.researcher import create_researcher
from app.agents.writer import create_writer
from app.agents.critic import create_critic
from app.engines.orchestrator import PipelineOrchestrator, SupervisorOrchestrator
from app.tools.calculator import Calculator
from app.tools.text_analyzer import TextAnalyzer

router = APIRouter(prefix="/api/agents", tags=["agents"])

DEFAULT_SYSTEM_PROMPT = """You are a helpful AI assistant called Agent Forge. You have access to tools that you can use to answer questions. Use them when appropriate. Be concise and direct in your responses."""


def _create_default_agent() -> Agent:
    provider_kwargs = {}
    if settings.llm_provider == "openai":
        provider_kwargs = {"api_key": settings.openai_api_key, "model": settings.openai_model}
    else:
        provider_kwargs = {
            "api_key": settings.anthropic_api_key,
            "model": settings.anthropic_model,
        }

    llm = create_provider(settings.llm_provider, **provider_kwargs)
    return Agent(
        name="default",
        system_prompt=DEFAULT_SYSTEM_PROMPT,
        llm=llm,
        tools=[Calculator(), TextAnalyzer()],
    )


AGENT_REGISTRY: dict[str, dict] = {
    "default": {
        "name": "default",
        "description": "General-purpose agent with calculator and text analysis tools",
        "tools": ["calculator", "text_analyzer"],
        "factory": _create_default_agent,
    },
}


@router.get("", response_model=list[AgentInfo])
async def list_agents() -> list[AgentInfo]:
    return [
        AgentInfo(name=a["name"], description=a["description"], tools=a["tools"])
        for a in AGENT_REGISTRY.values()
    ]


@router.post("/run", response_model=AgentRunResponse)
async def run_agent(request: AgentRunRequest) -> AgentRunResponse:
    reg = AGENT_REGISTRY.get(request.agent_name)
    if not reg:
        raise HTTPException(status_code=404, detail=f"Agent '{request.agent_name}' not found")

    try:
        agent = reg["factory"]()
        result = await agent.run(request.input, context=request.context)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    return AgentRunResponse(
        answer=result.answer,
        events=[asdict(e) for e in result.events],
        iterations=result.iterations,
    )


def _create_llm() -> LLMProvider:
    if settings.llm_provider == "openai":
        return create_provider("openai", api_key=settings.openai_api_key, model=settings.openai_model)
    return create_provider(
        "anthropic", api_key=settings.anthropic_api_key, model=settings.anthropic_model
    )


@router.post("/orchestrate", response_model=OrchestrationResponse)
async def orchestrate(request: OrchestrationRequest) -> OrchestrationResponse:
    llm = _create_llm()

    if request.mode == "pipeline":
        agents = [
            create_researcher(llm),
            create_writer(llm),
            create_critic(llm),
        ]
        orchestrator = PipelineOrchestrator(agents)
    elif request.mode == "supervisor":
        supervisor = create_planner(llm)
        specialists = {
            "researcher": create_researcher(llm),
            "writer": create_writer(llm),
            "critic": create_critic(llm),
        }
        orchestrator = SupervisorOrchestrator(supervisor, specialists)
    else:
        raise HTTPException(status_code=400, detail=f"Unknown orchestration mode: {request.mode}")

    try:
        result = await orchestrator.run(request.goal)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    return OrchestrationResponse(
        final_output=result.final_output,
        events=[asdict(e) for e in result.events],
        agent_outputs=result.agent_outputs,
    )
