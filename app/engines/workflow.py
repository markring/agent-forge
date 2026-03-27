from __future__ import annotations

import logging
from collections import deque
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

from app.core.agent import Agent
from app.core.llm import LLMProvider
from app.core.tool import Tool
from app.tools.calculator import Calculator
from app.tools.text_analyzer import TextAnalyzer

logger = logging.getLogger(__name__)


@dataclass
class WorkflowNode:
    id: str
    type: str  # "agent", "tool", "condition", "input", "output"
    config: dict[str, Any] = field(default_factory=dict)
    # IDs of nodes whose outputs feed into this node
    inputs: list[str] = field(default_factory=list)
    # IDs of nodes this node feeds into
    outputs: list[str] = field(default_factory=list)


@dataclass
class WorkflowEvent:
    type: str  # node_start, node_complete, node_error, workflow_complete
    node_id: str
    node_type: str
    data: dict[str, Any] = field(default_factory=dict)


@dataclass
class WorkflowResult:
    success: bool
    final_output: str
    node_outputs: dict[str, str] = field(default_factory=dict)
    events: list[WorkflowEvent] = field(default_factory=list)


class WorkflowEngine:
    """Executes a DAG of workflow nodes in topological order."""

    def __init__(self, llm: LLMProvider) -> None:
        self.llm = llm
        self._tool_map: dict[str, Tool] = {
            "calculator": Calculator(),
            "text_analyzer": TextAnalyzer(),
        }

    def parse_definition(self, definition: dict) -> list[WorkflowNode]:
        """Parse a Drawflow-exported JSON into WorkflowNode list."""
        nodes: dict[str, WorkflowNode] = {}

        drawflow_data = definition.get("drawflow", {}).get("Home", {}).get("data", {})
        if not drawflow_data:
            # Fallback: treat definition as a flat node list
            for node_data in definition.get("nodes", []):
                node = WorkflowNode(
                    id=str(node_data["id"]),
                    type=node_data.get("type", "agent"),
                    config=node_data.get("config", {}),
                )
                nodes[node.id] = node
            # Wire connections from flat format
            for conn in definition.get("connections", []):
                src = str(conn["from"])
                dst = str(conn["to"])
                if src in nodes and dst in nodes:
                    nodes[src].outputs.append(dst)
                    nodes[dst].inputs.append(src)
            return list(nodes.values())

        # Parse Drawflow format
        for node_id_str, node_data in drawflow_data.items():
            node_id = str(node_data.get("id", node_id_str))
            node = WorkflowNode(
                id=node_id,
                type=node_data.get("name", "agent"),
                config=node_data.get("data", {}),
            )
            nodes[node_id] = node

        # Wire connections from Drawflow format
        for node_id_str, node_data in drawflow_data.items():
            node_id = str(node_data.get("id", node_id_str))
            for output_group in node_data.get("outputs", {}).values():
                for conn in output_group.get("connections", []):
                    target_id = str(conn["node"])
                    if node_id in nodes and target_id in nodes:
                        nodes[node_id].outputs.append(target_id)
                        nodes[target_id].inputs.append(node_id)

        return list(nodes.values())

    def topological_sort(self, nodes: list[WorkflowNode]) -> list[WorkflowNode]:
        """Sort nodes in execution order. Raises ValueError if graph has cycles."""
        node_map = {n.id: n for n in nodes}
        in_degree: dict[str, int] = {n.id: len(n.inputs) for n in nodes}
        queue: deque[str] = deque(nid for nid, deg in in_degree.items() if deg == 0)
        sorted_nodes: list[WorkflowNode] = []

        while queue:
            nid = queue.popleft()
            sorted_nodes.append(node_map[nid])
            for out_id in node_map[nid].outputs:
                in_degree[out_id] -= 1
                if in_degree[out_id] == 0:
                    queue.append(out_id)

        if len(sorted_nodes) != len(nodes):
            raise ValueError("Workflow contains a cycle — cannot execute")

        return sorted_nodes

    async def execute(
        self, definition: dict, initial_input: str
    ) -> WorkflowResult:
        nodes = self.parse_definition(definition)
        if not nodes:
            return WorkflowResult(success=False, final_output="No nodes in workflow")

        sorted_nodes = self.topological_sort(nodes)
        node_outputs: dict[str, str] = {}
        events: list[WorkflowEvent] = []

        for node in sorted_nodes:
            # Gather input from upstream nodes or use initial input
            if node.inputs:
                input_text = "\n\n".join(
                    f"[{nid}]: {node_outputs.get(nid, '')}" for nid in node.inputs
                )
            else:
                input_text = initial_input

            events.append(
                WorkflowEvent(
                    type="node_start",
                    node_id=node.id,
                    node_type=node.type,
                    data={"input_preview": input_text[:200]},
                )
            )

            try:
                output = await self._execute_node(node, input_text)
                node_outputs[node.id] = output
                events.append(
                    WorkflowEvent(
                        type="node_complete",
                        node_id=node.id,
                        node_type=node.type,
                        data={"output_preview": output[:200]},
                    )
                )
            except Exception as e:
                error_msg = f"Error in node {node.id}: {e}"
                node_outputs[node.id] = error_msg
                events.append(
                    WorkflowEvent(
                        type="node_error",
                        node_id=node.id,
                        node_type=node.type,
                        data={"error": str(e)},
                    )
                )

        # Final output is from the last node with no downstream connections
        output_nodes = [n for n in sorted_nodes if not n.outputs]
        final_output = "\n\n".join(node_outputs.get(n.id, "") for n in output_nodes)

        events.append(
            WorkflowEvent(
                type="workflow_complete",
                node_id="",
                node_type="workflow",
                data={"final_output": final_output[:500]},
            )
        )

        return WorkflowResult(
            success=True,
            final_output=final_output,
            node_outputs=node_outputs,
            events=events,
        )

    async def execute_stream(
        self, definition: dict, initial_input: str
    ) -> AsyncIterator[WorkflowEvent]:
        nodes = self.parse_definition(definition)
        if not nodes:
            yield WorkflowEvent(
                type="node_error", node_id="", node_type="workflow",
                data={"error": "No nodes in workflow"},
            )
            return

        sorted_nodes = self.topological_sort(nodes)
        node_outputs: dict[str, str] = {}

        for node in sorted_nodes:
            if node.inputs:
                input_text = "\n\n".join(
                    f"[{nid}]: {node_outputs.get(nid, '')}" for nid in node.inputs
                )
            else:
                input_text = initial_input

            yield WorkflowEvent(
                type="node_start", node_id=node.id, node_type=node.type,
                data={"input_preview": input_text[:200]},
            )

            try:
                output = await self._execute_node(node, input_text)
                node_outputs[node.id] = output
                yield WorkflowEvent(
                    type="node_complete", node_id=node.id, node_type=node.type,
                    data={"output_preview": output[:200]},
                )
            except Exception as e:
                node_outputs[node.id] = f"Error: {e}"
                yield WorkflowEvent(
                    type="node_error", node_id=node.id, node_type=node.type,
                    data={"error": str(e)},
                )

        output_nodes = [n for n in sorted_nodes if not n.outputs]
        final_output = "\n\n".join(node_outputs.get(n.id, "") for n in output_nodes)

        yield WorkflowEvent(
            type="workflow_complete", node_id="", node_type="workflow",
            data={"final_output": final_output[:500]},
        )

    async def _execute_node(self, node: WorkflowNode, input_text: str) -> str:
        if node.type == "input":
            return input_text

        elif node.type == "output":
            return input_text

        elif node.type == "agent":
            agent_role = node.config.get("role", "assistant")
            system_prompt = node.config.get(
                "system_prompt",
                f"You are a {agent_role}. Process the input and produce a clear output.",
            )
            agent = Agent(name=agent_role, system_prompt=system_prompt, llm=self.llm)
            result = await agent.run(input_text)
            return result.answer

        elif node.type == "tool":
            tool_name = node.config.get("tool_name", "")
            tool = self._tool_map.get(tool_name)
            if not tool:
                return f"Unknown tool: {tool_name}"
            args = dict(node.config.get("arguments", {}))
            # Allow referencing input text in tool arguments
            for key, val in args.items():
                if isinstance(val, str) and val == "$input":
                    args[key] = input_text
            return await tool.execute(**args)

        elif node.type == "condition":
            condition_expr = node.config.get("condition", "")
            # Simple keyword-based condition evaluation
            if condition_expr and condition_expr.lower() in input_text.lower():
                return input_text
            return f"Condition '{condition_expr}' not met"

        return f"Unknown node type: {node.type}"
