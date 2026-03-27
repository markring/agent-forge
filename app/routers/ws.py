from __future__ import annotations

import json
import logging
from dataclasses import asdict

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.config import settings
from app.core.agent import Agent
from app.core.llm import LLMProvider, create_provider
from app.agents.planner import create_planner
from app.agents.researcher import create_researcher
from app.agents.writer import create_writer
from app.agents.critic import create_critic
from app.engines.orchestrator import PipelineOrchestrator, SupervisorOrchestrator
from app.engines.task_decomposer import TaskDecomposer
from app.tools.calculator import Calculator
from app.tools.text_analyzer import TextAnalyzer

logger = logging.getLogger("agent_forge")
router = APIRouter(tags=["websocket"])

SYSTEM_PROMPT = """You are a helpful AI assistant called Agent Forge. You have access to tools that you can use to answer questions. Use them when appropriate. Be concise and direct in your responses."""


def _create_llm() -> LLMProvider:
    if settings.llm_provider == "openai":
        return create_provider("openai", api_key=settings.openai_api_key, model=settings.openai_model)
    return create_provider(
        "anthropic", api_key=settings.anthropic_api_key, model=settings.anthropic_model
    )


async def _send_error(ws: WebSocket, message: str) -> None:
    await ws.send_text(json.dumps({
        "type": "error",
        "agent_name": "system",
        "data": {"message": message},
    }))


@router.websocket("/ws/agent")
async def agent_websocket(websocket: WebSocket) -> None:
    await websocket.accept()
    llm = _create_llm()
    agent = Agent(
        name="default",
        system_prompt=SYSTEM_PROMPT,
        llm=llm,
        tools=[Calculator(), TextAnalyzer()],
    )

    try:
        while True:
            data = await websocket.receive_text()
            payload = json.loads(data)
            input_text = payload.get("input", "")

            try:
                async for event in agent.run_stream(input_text):
                    await websocket.send_text(json.dumps(asdict(event)))
            except Exception as e:
                logger.exception("Agent WS error")
                await _send_error(websocket, str(e))
    except WebSocketDisconnect:
        pass


@router.websocket("/ws/orchestrate")
async def orchestration_websocket(websocket: WebSocket) -> None:
    await websocket.accept()

    try:
        while True:
            data = await websocket.receive_text()
            payload = json.loads(data)
            goal = payload.get("goal", "")
            mode = payload.get("mode", "pipeline")

            llm = _create_llm()

            try:
                if mode == "pipeline":
                    agents = [
                        create_researcher(llm),
                        create_writer(llm),
                        create_critic(llm),
                    ]
                    orchestrator = PipelineOrchestrator(agents)
                else:
                    supervisor = create_planner(llm)
                    specialists = {
                        "researcher": create_researcher(llm),
                        "writer": create_writer(llm),
                        "critic": create_critic(llm),
                    }
                    orchestrator = SupervisorOrchestrator(supervisor, specialists)

                async for event in orchestrator.run_stream(goal):
                    await websocket.send_text(json.dumps(asdict(event)))
            except Exception as e:
                logger.exception("Orchestration WS error")
                await _send_error(websocket, str(e))
    except WebSocketDisconnect:
        pass


@router.websocket("/ws/task")
async def task_websocket(websocket: WebSocket) -> None:
    await websocket.accept()

    try:
        while True:
            data = await websocket.receive_text()
            payload = json.loads(data)
            goal = payload.get("goal", "")

            try:
                llm = _create_llm()
                decomposer = TaskDecomposer(llm)

                async for event in decomposer.run_stream(goal):
                    await websocket.send_text(json.dumps(asdict(event)))
            except Exception as e:
                logger.exception("Task WS error")
                await _send_error(websocket, str(e))
    except WebSocketDisconnect:
        pass
