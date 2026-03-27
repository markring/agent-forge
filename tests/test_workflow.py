from __future__ import annotations

import pytest

from app.core.llm import LLMProvider
from app.core.message import AssistantMessage
from app.engines.workflow import WorkflowEngine, WorkflowNode


class MockLLM(LLMProvider):
    def __init__(self, response: str = "Mock output") -> None:
        self._response = response

    async def complete(self, messages, tools=None, system=None):
        return AssistantMessage(content=self._response)

    async def stream(self, messages, tools=None, system=None):
        yield self._response


class TestWorkflowEngine:
    def _make_engine(self, response: str = "Mock output") -> WorkflowEngine:
        return WorkflowEngine(MockLLM(response))

    def test_parse_flat_definition(self):
        engine = self._make_engine()
        definition = {
            "nodes": [
                {"id": "1", "type": "input", "config": {}},
                {"id": "2", "type": "agent", "config": {"role": "writer"}},
                {"id": "3", "type": "output", "config": {}},
            ],
            "connections": [
                {"from": "1", "to": "2"},
                {"from": "2", "to": "3"},
            ],
        }
        nodes = engine.parse_definition(definition)
        assert len(nodes) == 3

        node_map = {n.id: n for n in nodes}
        assert node_map["1"].outputs == ["2"]
        assert node_map["2"].inputs == ["1"]
        assert node_map["2"].outputs == ["3"]
        assert node_map["3"].inputs == ["2"]

    def test_topological_sort(self):
        engine = self._make_engine()
        nodes = [
            WorkflowNode(id="3", type="output", inputs=["2"], outputs=[]),
            WorkflowNode(id="1", type="input", inputs=[], outputs=["2"]),
            WorkflowNode(id="2", type="agent", inputs=["1"], outputs=["3"]),
        ]
        sorted_nodes = engine.topological_sort(nodes)
        ids = [n.id for n in sorted_nodes]
        assert ids.index("1") < ids.index("2") < ids.index("3")

    def test_cycle_detection(self):
        engine = self._make_engine()
        nodes = [
            WorkflowNode(id="1", type="agent", inputs=["2"], outputs=["2"]),
            WorkflowNode(id="2", type="agent", inputs=["1"], outputs=["1"]),
        ]
        with pytest.raises(ValueError, match="cycle"):
            engine.topological_sort(nodes)

    @pytest.mark.asyncio
    async def test_execute_simple_pipeline(self):
        engine = self._make_engine("Processed result")
        definition = {
            "nodes": [
                {"id": "1", "type": "input", "config": {}},
                {"id": "2", "type": "agent", "config": {"role": "writer"}},
                {"id": "3", "type": "output", "config": {}},
            ],
            "connections": [
                {"from": "1", "to": "2"},
                {"from": "2", "to": "3"},
            ],
        }

        result = await engine.execute(definition, "Hello world")
        assert result.success
        assert len(result.node_outputs) == 3
        assert result.node_outputs["1"] == "Hello world"  # input passthrough
        assert result.node_outputs["2"] == "Processed result"  # agent output

        event_types = [e.type for e in result.events]
        assert "node_start" in event_types
        assert "node_complete" in event_types
        assert "workflow_complete" in event_types

    @pytest.mark.asyncio
    async def test_execute_tool_node(self):
        engine = self._make_engine()
        definition = {
            "nodes": [
                {"id": "1", "type": "input", "config": {}},
                {"id": "2", "type": "tool", "config": {"tool_name": "calculator", "arguments": {"expression": "2+3"}}},
                {"id": "3", "type": "output", "config": {}},
            ],
            "connections": [
                {"from": "1", "to": "2"},
                {"from": "2", "to": "3"},
            ],
        }
        result = await engine.execute(definition, "calculate")
        assert result.success
        assert result.node_outputs["2"] == "5"

    @pytest.mark.asyncio
    async def test_execute_empty_workflow(self):
        engine = self._make_engine()
        result = await engine.execute({"nodes": [], "connections": []}, "test")
        assert not result.success

    @pytest.mark.asyncio
    async def test_stream_execution(self):
        engine = self._make_engine("Streamed output")
        definition = {
            "nodes": [
                {"id": "1", "type": "input", "config": {}},
                {"id": "2", "type": "output", "config": {}},
            ],
            "connections": [{"from": "1", "to": "2"}],
        }

        events = []
        async for event in engine.execute_stream(definition, "test input"):
            events.append(event)

        event_types = [e.type for e in events]
        assert "workflow_complete" in event_types

    @pytest.mark.asyncio
    async def test_condition_node(self):
        engine = self._make_engine()
        definition = {
            "nodes": [
                {"id": "1", "type": "input", "config": {}},
                {"id": "2", "type": "condition", "config": {"condition": "error"}},
                {"id": "3", "type": "output", "config": {}},
            ],
            "connections": [
                {"from": "1", "to": "2"},
                {"from": "2", "to": "3"},
            ],
        }

        # Condition met
        result = await engine.execute(definition, "There was an error in the system")
        assert "error" not in result.node_outputs["2"].lower() or "not met" not in result.node_outputs["2"].lower()

        # Condition not met
        result2 = await engine.execute(definition, "Everything is fine")
        assert "not met" in result2.node_outputs["2"].lower()
