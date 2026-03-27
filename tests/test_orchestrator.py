from __future__ import annotations

import pytest

from app.core.agent import Agent
from app.core.llm import LLMProvider
from app.core.message import AssistantMessage
from app.engines.orchestrator import (
    PipelineOrchestrator,
    SupervisorOrchestrator,
    _parse_delegations,
)


class MockLLM(LLMProvider):
    def __init__(self, responses: list[AssistantMessage]) -> None:
        self._responses = list(responses)
        self._call_count = 0

    async def complete(self, messages, tools=None, system=None):
        response = self._responses[min(self._call_count, len(self._responses) - 1)]
        self._call_count += 1
        return response

    async def stream(self, messages, tools=None, system=None):
        response = self._responses[min(self._call_count, len(self._responses) - 1)]
        self._call_count += 1
        if response.content:
            yield response.content


class TestParseDelegations:
    def test_basic_parsing(self):
        text = """Here's my plan:
DELEGATE [researcher]: Find information about Python
DELEGATE [writer]: Write a summary based on the research
DELEGATE [critic]: Review the summary
SYNTHESIZE"""
        result = _parse_delegations(text)
        assert len(result) == 3
        assert result[0] == ("researcher", "Find information about Python")
        assert result[1] == ("writer", "Write a summary based on the research")
        assert result[2] == ("critic", "Review the summary")

    def test_no_brackets(self):
        text = "DELEGATE researcher: Do some research"
        result = _parse_delegations(text)
        assert len(result) == 1
        assert result[0] == ("researcher", "Do some research")

    def test_empty(self):
        result = _parse_delegations("No delegations here")
        assert len(result) == 0


class TestPipelineOrchestrator:
    @pytest.mark.asyncio
    async def test_sequential_pipeline(self):
        agent_a = Agent(
            name="researcher",
            system_prompt="Research",
            llm=MockLLM([AssistantMessage(content="Research findings about topic X")]),
        )
        agent_b = Agent(
            name="writer",
            system_prompt="Write",
            llm=MockLLM([AssistantMessage(content="Polished article about topic X")]),
        )
        agent_c = Agent(
            name="critic",
            system_prompt="Critique",
            llm=MockLLM([AssistantMessage(content="Score: 8/10. Well written.")]),
        )

        orchestrator = PipelineOrchestrator([agent_a, agent_b, agent_c])
        result = await orchestrator.run("Write about topic X")

        assert result.final_output == "Score: 8/10. Well written."
        assert "researcher" in result.agent_outputs
        assert "writer" in result.agent_outputs
        assert "critic" in result.agent_outputs
        assert len(result.events) > 0

    @pytest.mark.asyncio
    async def test_pipeline_stream(self):
        agent_a = Agent(
            name="agent_a",
            system_prompt="A",
            llm=MockLLM([AssistantMessage(content="Output A")]),
        )
        agent_b = Agent(
            name="agent_b",
            system_prompt="B",
            llm=MockLLM([AssistantMessage(content="Output B")]),
        )

        orchestrator = PipelineOrchestrator([agent_a, agent_b])
        events = []
        async for event in orchestrator.run_stream("Go"):
            events.append(event)

        event_types = [e.type for e in events]
        assert "agent_start" in event_types
        assert "agent_complete" in event_types
        assert "orchestration_complete" in event_types


class TestSupervisorOrchestrator:
    @pytest.mark.asyncio
    async def test_supervisor_delegates(self):
        # Supervisor creates plan, then synthesizes
        supervisor_llm = MockLLM([
            AssistantMessage(
                content="DELEGATE [researcher]: Research the topic\nDELEGATE [writer]: Write it up\nSYNTHESIZE"
            ),
            AssistantMessage(content="Final synthesized output combining research and writing."),
        ])
        supervisor = Agent(name="supervisor", system_prompt="Plan", llm=supervisor_llm)

        specialists = {
            "researcher": Agent(
                name="researcher",
                system_prompt="Research",
                llm=MockLLM([AssistantMessage(content="Research data here")]),
            ),
            "writer": Agent(
                name="writer",
                system_prompt="Write",
                llm=MockLLM([AssistantMessage(content="Written content here")]),
            ),
        }

        orchestrator = SupervisorOrchestrator(supervisor, specialists)
        result = await orchestrator.run("Create a report")

        assert "synthesized" in result.final_output.lower() or len(result.final_output) > 0
        assert "researcher" in result.agent_outputs
        assert "writer" in result.agent_outputs

    @pytest.mark.asyncio
    async def test_supervisor_handles_unknown_agent(self):
        supervisor_llm = MockLLM([
            AssistantMessage(content="DELEGATE [unknown_agent]: Do something\nSYNTHESIZE"),
            AssistantMessage(content="Could not complete."),
        ])
        supervisor = Agent(name="supervisor", system_prompt="Plan", llm=supervisor_llm)

        orchestrator = SupervisorOrchestrator(supervisor, specialists={})
        result = await orchestrator.run("Do something")

        error_events = [e for e in result.events if e.type == "error"]
        assert len(error_events) == 1
        assert "unknown_agent" in error_events[0].data["message"].lower()
