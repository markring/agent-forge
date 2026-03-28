from __future__ import annotations

import json
import logging
import re
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

from app.core.agent import Agent
from app.core.llm import LLMProvider
from app.agents.executor import create_executor

logger = logging.getLogger(__name__)

PLANNER_SYSTEM_PROMPT = """You are a Task Planning Agent. Given a high-level goal, you decompose it into concrete, executable steps.

Output your plan as a JSON array of step objects. Each step must have:
- "step": step number (integer)
- "action": what to do (string)
- "depends_on": list of step numbers this depends on (empty list if none)

Example output:
```json
[
  {"step": 1, "action": "Research the key concepts of the topic", "depends_on": []},
  {"step": 2, "action": "Create an outline based on the research", "depends_on": [1]},
  {"step": 3, "action": "Write the first draft following the outline", "depends_on": [2]},
  {"step": 4, "action": "Review and refine the draft", "depends_on": [3]}
]
```

Keep the plan to 3-7 steps. Be specific and actionable. Output ONLY the JSON array, no other text."""

REPLAN_SYSTEM_PROMPT = """You are a Task Re-Planning Agent. A step in the plan has failed or produced insufficient results. You need to adjust the remaining plan.

You will receive:
- The original goal
- The original plan
- Results so far (which steps succeeded and what they produced)
- The failed step and its error

Output a revised JSON array of remaining steps (do not include already-completed steps). Same format as before:
```json
[{"step": N, "action": "...", "depends_on": []}]
```

Output ONLY the JSON array."""


@dataclass
class TaskStep:
    step: int
    action: str
    depends_on: list[int] = field(default_factory=list)


@dataclass
class StepResult:
    step: int
    action: str
    status: str  # "completed", "failed"
    output: str


@dataclass
class TaskEvent:
    type: str  # planning, step_start, step_complete, step_failed, replanning, task_complete, error
    data: dict[str, Any] = field(default_factory=dict)


@dataclass
class TaskResult:
    goal: str
    plan: list[TaskStep]
    step_results: list[StepResult]
    final_output: str
    events: list[TaskEvent] = field(default_factory=list)
    success: bool = True


class TaskDecomposer:
    def __init__(
        self,
        llm: LLMProvider,
        max_replans: int = 2,
    ) -> None:
        self.llm = llm
        self.planner = Agent(name="planner", system_prompt=PLANNER_SYSTEM_PROMPT, llm=llm)
        self.replanner = Agent(name="replanner", system_prompt=REPLAN_SYSTEM_PROMPT, llm=llm)
        self.max_replans = max_replans

    async def run(self, goal: str) -> TaskResult:
        events: list[TaskEvent] = []
        step_results: list[StepResult] = []

        # Phase 1: Plan
        events.append(TaskEvent(type="planning", data={"goal": goal}))
        plan = await self._create_plan(goal)
        events.append(TaskEvent(type="plan_created", data={"steps": [s.__dict__ for s in plan]}))

        if not plan:
            events.append(TaskEvent(type="error", data={"message": "Failed to create plan"}))
            return TaskResult(
                goal=goal, plan=[], step_results=[], final_output="Failed to create plan",
                events=events, success=False,
            )

        # Phase 2: Execute steps
        replans = 0
        remaining_steps = list(plan)

        while remaining_steps:
            step = remaining_steps.pop(0)
            events.append(
                TaskEvent(type="step_start", data={"step": step.step, "action": step.action})
            )

            context = self._build_context(goal, step, step_results)
            executor = create_executor(self.llm)

            try:
                result = await executor.run(context)
                sr = StepResult(
                    step=step.step, action=step.action,
                    status="completed", output=result.answer,
                )
                step_results.append(sr)
                events.append(
                    TaskEvent(
                        type="step_complete",
                        data={"step": step.step, "output_preview": result.answer[:300]},
                    )
                )
            except Exception as e:
                sr = StepResult(
                    step=step.step, action=step.action,
                    status="failed", output=str(e),
                )
                step_results.append(sr)
                events.append(
                    TaskEvent(type="step_failed", data={"step": step.step, "error": str(e)})
                )

                # Attempt replan
                if replans < self.max_replans:
                    replans += 1
                    events.append(TaskEvent(type="replanning", data={"attempt": replans}))
                    new_steps = await self._replan(goal, plan, step_results, step, str(e))
                    if new_steps:
                        remaining_steps = new_steps
                        events.append(
                            TaskEvent(
                                type="plan_revised",
                                data={"steps": [s.__dict__ for s in new_steps]},
                            )
                        )
                        continue

        # Phase 3: Synthesize final output
        final_output = self._synthesize(goal, step_results)
        events.append(TaskEvent(type="task_complete", data={"final_output": final_output[:500]}))

        return TaskResult(
            goal=goal,
            plan=plan,
            step_results=step_results,
            final_output=final_output,
            events=events,
        )

    async def run_stream(self, goal: str) -> AsyncIterator[TaskEvent]:
        yield TaskEvent(type="planning", data={"goal": goal})
        plan = await self._create_plan(goal)
        yield TaskEvent(type="plan_created", data={"steps": [s.__dict__ for s in plan]})

        if not plan:
            yield TaskEvent(type="error", data={"message": "Failed to create plan"})
            return

        step_results: list[StepResult] = []
        replans = 0
        remaining_steps = list(plan)

        while remaining_steps:
            step = remaining_steps.pop(0)
            yield TaskEvent(type="step_start", data={"step": step.step, "action": step.action})

            context = self._build_context(goal, step, step_results)
            executor = create_executor(self.llm)

            try:
                answer = ""
                async for evt in executor.run_stream(context):
                    # Forward thinking and token events with step context
                    if evt.type.value in ("thinking", "token"):
                        yield TaskEvent(
                            type=evt.type.value,
                            data={"step": step.step, **evt.data},
                        )
                    elif evt.type.value == "answer":
                        answer = evt.data.get("content", "")

                sr = StepResult(
                    step=step.step, action=step.action,
                    status="completed", output=answer,
                )
                step_results.append(sr)
                yield TaskEvent(
                    type="step_complete",
                    data={"step": step.step, "output_preview": answer[:300]},
                )
            except Exception as e:
                sr = StepResult(
                    step=step.step, action=step.action,
                    status="failed", output=str(e),
                )
                step_results.append(sr)
                yield TaskEvent(type="step_failed", data={"step": step.step, "error": str(e)})

                if replans < self.max_replans:
                    replans += 1
                    yield TaskEvent(type="replanning", data={"attempt": replans})
                    new_steps = await self._replan(goal, plan, step_results, step, str(e))
                    if new_steps:
                        remaining_steps = new_steps
                        yield TaskEvent(
                            type="plan_revised",
                            data={"steps": [s.__dict__ for s in new_steps]},
                        )
                        continue

        final_output = self._synthesize(goal, step_results)
        yield TaskEvent(type="task_complete", data={"final_output": final_output[:500]})

    async def _create_plan(self, goal: str) -> list[TaskStep]:
        result = await self.planner.run(goal)
        return _parse_plan(result.answer)

    async def _replan(
        self,
        goal: str,
        original_plan: list[TaskStep],
        results_so_far: list[StepResult],
        failed_step: TaskStep,
        error: str,
    ) -> list[TaskStep]:
        prompt = (
            f"Original goal: {goal}\n\n"
            f"Original plan: {json.dumps([s.__dict__ for s in original_plan])}\n\n"
            f"Completed steps:\n"
            + "\n".join(
                f"  Step {r.step}: {r.status} - {r.output[:100]}"
                for r in results_so_far
                if r.status == "completed"
            )
            + f"\n\nFailed step {failed_step.step}: {failed_step.action}\n"
            f"Error: {error}\n\n"
            f"Create a revised plan for the remaining work."
        )
        result = await self.replanner.run(prompt)
        return _parse_plan(result.answer)

    def _build_context(
        self, goal: str, step: TaskStep, prior_results: list[StepResult]
    ) -> str:
        parts = [f"Original goal: {goal}", f"Current step: {step.action}"]
        if prior_results:
            parts.append("Results from previous steps:")
            for r in prior_results:
                if r.status == "completed":
                    parts.append(f"  Step {r.step} ({r.action}): {r.output[:300]}")
        return "\n\n".join(parts)

    def _synthesize(self, goal: str, step_results: list[StepResult]) -> str:
        completed = [r for r in step_results if r.status == "completed"]
        if not completed:
            return "No steps were completed successfully."

        parts = [f"Goal: {goal}\n"]
        for r in completed:
            parts.append(f"## Step {r.step}: {r.action}\n{r.output}\n")

        return "\n".join(parts)


def _parse_plan(text: str) -> list[TaskStep]:
    """Extract a JSON plan from the LLM response."""
    # Try to find JSON array in the response
    json_match = re.search(r'\[.*\]', text, re.DOTALL)
    if not json_match:
        return []

    try:
        data = json.loads(json_match.group())
        steps = []
        for item in data:
            steps.append(
                TaskStep(
                    step=item.get("step", len(steps) + 1),
                    action=item.get("action", ""),
                    depends_on=item.get("depends_on", []),
                )
            )
        return steps
    except (json.JSONDecodeError, KeyError, TypeError):
        return []
