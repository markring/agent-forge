from __future__ import annotations

import json

import pytest

from app.core.llm import LLMProvider
from app.core.message import AssistantMessage
from app.engines.task_decomposer import TaskDecomposer, TaskStep, _parse_plan


class MockLLM(LLMProvider):
    def __init__(self, responses: list[str]) -> None:
        self._responses = responses
        self._call_count = 0

    async def complete(self, messages, tools=None, system=None):
        resp = self._responses[min(self._call_count, len(self._responses) - 1)]
        self._call_count += 1
        return AssistantMessage(content=resp)

    async def stream(self, messages, tools=None, system=None):
        resp = self._responses[min(self._call_count, len(self._responses) - 1)]
        self._call_count += 1
        yield resp


class TestParsePlan:
    def test_valid_json_plan(self):
        text = """Here's the plan:
```json
[
  {"step": 1, "action": "Research the topic", "depends_on": []},
  {"step": 2, "action": "Write an outline", "depends_on": [1]},
  {"step": 3, "action": "Draft the content", "depends_on": [2]}
]
```"""
        steps = _parse_plan(text)
        assert len(steps) == 3
        assert steps[0].step == 1
        assert steps[0].action == "Research the topic"
        assert steps[1].depends_on == [1]

    def test_bare_json(self):
        text = '[{"step": 1, "action": "Do something", "depends_on": []}]'
        steps = _parse_plan(text)
        assert len(steps) == 1
        assert steps[0].action == "Do something"

    def test_invalid_json(self):
        steps = _parse_plan("This is not json at all")
        assert len(steps) == 0

    def test_empty_array(self):
        steps = _parse_plan("[]")
        assert len(steps) == 0


class TestTaskDecomposer:
    @pytest.mark.asyncio
    async def test_full_run(self):
        plan_json = json.dumps([
            {"step": 1, "action": "Research Python async", "depends_on": []},
            {"step": 2, "action": "Write the guide", "depends_on": [1]},
        ])

        llm = MockLLM([
            plan_json,                    # planner creates plan
            "Research findings about async/await in Python",  # executor step 1
            "Complete guide to Python async",                 # executor step 2
        ])

        decomposer = TaskDecomposer(llm)
        result = await decomposer.run("Write a guide about Python async")

        assert result.success
        assert result.goal == "Write a guide about Python async"
        assert len(result.plan) == 2
        assert len(result.step_results) == 2
        assert result.step_results[0].status == "completed"
        assert result.step_results[1].status == "completed"
        assert "Python async" in result.final_output

        event_types = [e.type for e in result.events]
        assert "planning" in event_types
        assert "plan_created" in event_types
        assert "step_start" in event_types
        assert "step_complete" in event_types
        assert "task_complete" in event_types

    @pytest.mark.asyncio
    async def test_empty_plan(self):
        llm = MockLLM(["No valid plan here"])
        decomposer = TaskDecomposer(llm)
        result = await decomposer.run("Do something")

        assert not result.success
        assert "Failed to create plan" in result.final_output

    @pytest.mark.asyncio
    async def test_stream(self):
        plan_json = json.dumps([
            {"step": 1, "action": "Do the thing", "depends_on": []},
        ])

        llm = MockLLM([plan_json, "Done with the thing"])
        decomposer = TaskDecomposer(llm)

        events = []
        async for event in decomposer.run_stream("Simple goal"):
            events.append(event)

        event_types = [e.type for e in events]
        assert "planning" in event_types
        assert "plan_created" in event_types
        assert "step_start" in event_types
        assert "step_complete" in event_types
        assert "task_complete" in event_types

    @pytest.mark.asyncio
    async def test_multi_step_with_context(self):
        plan_json = json.dumps([
            {"step": 1, "action": "Gather data", "depends_on": []},
            {"step": 2, "action": "Analyze data", "depends_on": [1]},
            {"step": 3, "action": "Write report", "depends_on": [2]},
        ])

        llm = MockLLM([
            plan_json,
            "Data: metrics A, B, C",
            "Analysis: A is highest, C is lowest",
            "Report: Based on our analysis...",
        ])

        decomposer = TaskDecomposer(llm)
        result = await decomposer.run("Create a data report")

        assert len(result.step_results) == 3
        assert all(r.status == "completed" for r in result.step_results)
        assert "Step 1" in result.final_output
        assert "Step 2" in result.final_output
        assert "Step 3" in result.final_output
