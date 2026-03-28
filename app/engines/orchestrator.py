from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from app.core.agent import Agent
from app.core.message import AgentEvent, AgentEventType

logger = logging.getLogger(__name__)


class OrchestrationType(str, Enum):
    PIPELINE = "pipeline"
    SUPERVISOR = "supervisor"


@dataclass
class OrchestratorEvent:
    type: str
    agent_name: str
    data: dict[str, Any] = field(default_factory=dict)


@dataclass
class OrchestratorResult:
    final_output: str
    events: list[OrchestratorEvent] = field(default_factory=list)
    agent_outputs: dict[str, str] = field(default_factory=dict)


class PipelineOrchestrator:
    """Runs agents sequentially — each agent's output becomes the next agent's input."""

    def __init__(self, agents: list[Agent]) -> None:
        self.agents = agents

    async def run(self, initial_input: str) -> OrchestratorResult:
        events: list[OrchestratorEvent] = []
        agent_outputs: dict[str, str] = {}
        current_input = initial_input

        for agent in self.agents:
            events.append(
                OrchestratorEvent(
                    type="agent_start",
                    agent_name=agent.name,
                    data={"input_preview": current_input[:200]},
                )
            )

            result = await agent.run(current_input)

            events.append(
                OrchestratorEvent(
                    type="agent_complete",
                    agent_name=agent.name,
                    data={"output_preview": result.answer[:200], "iterations": result.iterations},
                )
            )
            for evt in result.events:
                events.append(
                    OrchestratorEvent(type=evt.type.value, agent_name=evt.agent_name, data=evt.data)
                )

            agent_outputs[agent.name] = result.answer
            current_input = (
                f"Previous agent ({agent.name}) produced the following output:\n\n"
                f"{result.answer}\n\n"
                f"Original goal: {initial_input}"
            )

        return OrchestratorResult(
            final_output=agent_outputs.get(self.agents[-1].name, ""),
            events=events,
            agent_outputs=agent_outputs,
        )

    async def run_stream(self, initial_input: str) -> AsyncIterator[OrchestratorEvent]:
        agent_outputs: dict[str, str] = {}
        current_input = initial_input

        for agent in self.agents:
            yield OrchestratorEvent(
                type="agent_start",
                agent_name=agent.name,
                data={"input_preview": current_input[:200]},
            )

            # Stream individual agent events in real-time
            answer = ""
            async for evt in agent.run_stream(current_input):
                yield OrchestratorEvent(
                    type=evt.type.value, agent_name=evt.agent_name, data=evt.data
                )
                if evt.type.value == "answer":
                    answer = evt.data.get("content", "")

            yield OrchestratorEvent(
                type="agent_complete",
                agent_name=agent.name,
                data={"output_preview": answer[:200]},
            )

            agent_outputs[agent.name] = answer
            current_input = (
                f"Previous agent ({agent.name}) produced the following output:\n\n"
                f"{answer}\n\n"
                f"Original goal: {initial_input}"
            )

        yield OrchestratorEvent(
            type="orchestration_complete",
            agent_name="orchestrator",
            data={"final_output": agent_outputs.get(self.agents[-1].name, "")},
        )


class SupervisorOrchestrator:
    """A supervisor agent delegates to specialist agents based on the task."""

    def __init__(self, supervisor: Agent, specialists: dict[str, Agent]) -> None:
        self.supervisor = supervisor
        self.specialists = specialists

    async def run(self, goal: str) -> OrchestratorResult:
        events: list[OrchestratorEvent] = []
        agent_outputs: dict[str, str] = {}

        # Supervisor creates a plan
        specialist_names = ", ".join(self.specialists.keys())
        supervisor_prompt = (
            f"Goal: {goal}\n\n"
            f"You are supervising these specialist agents: {specialist_names}\n\n"
            f"Create a plan that assigns tasks to these specialists. "
            f"For each step, specify the agent name and what they should do.\n"
            f"Format each delegation as:\n"
            f"DELEGATE [agent_name]: [task description]\n\n"
            f"After all delegations, write SYNTHESIZE to indicate you'll combine the results."
        )

        events.append(
            OrchestratorEvent(type="agent_start", agent_name="supervisor", data={"phase": "planning"})
        )
        plan_result = await self.supervisor.run(supervisor_prompt)
        events.append(
            OrchestratorEvent(
                type="agent_complete",
                agent_name="supervisor",
                data={"plan": plan_result.answer[:500]},
            )
        )

        # Parse delegations from the plan
        delegations = _parse_delegations(plan_result.answer)

        # Execute each delegation
        for agent_name, task in delegations:
            specialist = self.specialists.get(agent_name)
            if not specialist:
                events.append(
                    OrchestratorEvent(
                        type="error",
                        agent_name="supervisor",
                        data={"message": f"Unknown specialist: {agent_name}"},
                    )
                )
                continue

            events.append(
                OrchestratorEvent(
                    type="agent_start",
                    agent_name=agent_name,
                    data={"task": task[:200]},
                )
            )

            context_str = ""
            if agent_outputs:
                context_str = "\n\nPrior agent outputs:\n" + "\n".join(
                    f"- {name}: {output[:200]}" for name, output in agent_outputs.items()
                )

            result = await specialist.run(f"{task}{context_str}")

            for evt in result.events:
                events.append(
                    OrchestratorEvent(type=evt.type.value, agent_name=evt.agent_name, data=evt.data)
                )
            events.append(
                OrchestratorEvent(
                    type="agent_complete",
                    agent_name=agent_name,
                    data={"output_preview": result.answer[:200]},
                )
            )
            agent_outputs[agent_name] = result.answer

        # Supervisor synthesizes results
        synthesis_prompt = (
            f"Original goal: {goal}\n\n"
            f"Agent outputs:\n"
            + "\n".join(f"### {name}\n{output}" for name, output in agent_outputs.items())
            + "\n\nSynthesize these outputs into a final, cohesive response."
        )

        events.append(
            OrchestratorEvent(type="agent_start", agent_name="supervisor", data={"phase": "synthesis"})
        )
        synthesis = await self.supervisor.run(synthesis_prompt)
        events.append(
            OrchestratorEvent(
                type="agent_complete",
                agent_name="supervisor",
                data={"output_preview": synthesis.answer[:200]},
            )
        )

        return OrchestratorResult(
            final_output=synthesis.answer,
            events=events,
            agent_outputs=agent_outputs,
        )

    async def run_stream(self, goal: str) -> AsyncIterator[OrchestratorEvent]:
        agent_outputs: dict[str, str] = {}

        specialist_names = ", ".join(self.specialists.keys())
        supervisor_prompt = (
            f"Goal: {goal}\n\n"
            f"You are supervising these specialist agents: {specialist_names}\n\n"
            f"Create a plan that assigns tasks to these specialists. "
            f"For each step, specify the agent name and what they should do.\n"
            f"Format each delegation as:\n"
            f"DELEGATE [agent_name]: [task description]\n\n"
            f"After all delegations, write SYNTHESIZE to indicate you'll combine the results."
        )

        yield OrchestratorEvent(type="agent_start", agent_name="supervisor", data={"phase": "planning"})
        plan_answer = ""
        async for evt in self.supervisor.run_stream(supervisor_prompt):
            yield OrchestratorEvent(type=evt.type.value, agent_name=evt.agent_name, data=evt.data)
            if evt.type.value == "answer":
                plan_answer = evt.data.get("content", "")
        yield OrchestratorEvent(
            type="agent_complete", agent_name="supervisor", data={"plan": plan_answer[:500]}
        )

        delegations = _parse_delegations(plan_answer)

        for agent_name, task in delegations:
            specialist = self.specialists.get(agent_name)
            if not specialist:
                yield OrchestratorEvent(
                    type="error", agent_name="supervisor",
                    data={"message": f"Unknown specialist: {agent_name}"},
                )
                continue

            yield OrchestratorEvent(type="agent_start", agent_name=agent_name, data={"task": task[:200]})

            context_str = ""
            if agent_outputs:
                context_str = "\n\nPrior agent outputs:\n" + "\n".join(
                    f"- {name}: {output[:200]}" for name, output in agent_outputs.items()
                )

            answer = ""
            async for evt in specialist.run_stream(f"{task}{context_str}"):
                yield OrchestratorEvent(type=evt.type.value, agent_name=evt.agent_name, data=evt.data)
                if evt.type.value == "answer":
                    answer = evt.data.get("content", "")

            yield OrchestratorEvent(
                type="agent_complete", agent_name=agent_name,
                data={"output_preview": answer[:200]},
            )
            agent_outputs[agent_name] = answer

        synthesis_prompt = (
            f"Original goal: {goal}\n\n"
            f"Agent outputs:\n"
            + "\n".join(f"### {name}\n{output}" for name, output in agent_outputs.items())
            + "\n\nSynthesize these outputs into a final, cohesive response."
        )

        yield OrchestratorEvent(type="agent_start", agent_name="supervisor", data={"phase": "synthesis"})
        synthesis_answer = ""
        async for evt in self.supervisor.run_stream(synthesis_prompt):
            yield OrchestratorEvent(type=evt.type.value, agent_name=evt.agent_name, data=evt.data)
            if evt.type.value == "answer":
                synthesis_answer = evt.data.get("content", "")
        yield OrchestratorEvent(
            type="agent_complete", agent_name="supervisor",
            data={"output_preview": synthesis_answer[:200]},
        )

        yield OrchestratorEvent(
            type="orchestration_complete", agent_name="orchestrator",
            data={"final_output": synthesis_answer},
        )


def _parse_delegations(plan_text: str) -> list[tuple[str, str]]:
    """Extract DELEGATE [agent]: [task] pairs from supervisor's plan."""
    import re
    delegations: list[tuple[str, str]] = []
    for line in plan_text.split("\n"):
        line = line.strip()
        # Strip leading numbering like "1.", "1)", "- ", "* ", etc.
        line = re.sub(r'^[\d]+[.)]\s*', '', line).strip()
        line = re.sub(r'^[-*]\s*', '', line).strip()
        if line.upper().startswith("DELEGATE"):
            rest = line[len("DELEGATE"):].strip()
            if ":" in rest:
                # Handle both "DELEGATE [researcher]: task" and "DELEGATE researcher: task"
                agent_part, task = rest.split(":", 1)
                agent_name = agent_part.strip().strip("[]").lower()
                delegations.append((agent_name, task.strip()))
    return delegations
