from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

from app.config import settings
from app.core.llm import LLMProvider
from app.core.memory import ConversationMemory
from app.core.message import (
    AgentEvent,
    AgentEventType,
    AssistantMessage,
    Message,
    Role,
    ToolResult,
)
from app.core.tool import Tool, ToolRegistry

logger = logging.getLogger(__name__)


@dataclass
class AgentResult:
    answer: str
    events: list[AgentEvent] = field(default_factory=list)
    iterations: int = 0


class Agent:
    def __init__(
        self,
        name: str,
        system_prompt: str,
        llm: LLMProvider,
        tools: list[Tool] | None = None,
        max_iterations: int | None = None,
    ) -> None:
        self.name = name
        self.system_prompt = system_prompt
        self.llm = llm
        self.registry = ToolRegistry()
        for tool in tools or []:
            self.registry.register(tool)
        self.max_iterations = max_iterations or settings.max_agent_iterations
        self.memory = ConversationMemory()

    async def run(self, input_text: str, context: dict[str, Any] | None = None) -> AgentResult:
        events: list[AgentEvent] = []
        messages: list[Message | AssistantMessage | ToolResult] = list(self.memory.get_messages())
        user_content = input_text
        if context:
            user_content += f"\n\nContext: {context}"
        messages.append(Message(role=Role.USER, content=user_content))

        tools = self.registry.list_tools() or None
        iterations = 0

        while iterations < self.max_iterations:
            iterations += 1
            response = await self.llm.complete(messages, tools=tools, system=self.system_prompt)

            if not response.tool_calls:
                answer = response.content or ""
                events.append(
                    AgentEvent(
                        type=AgentEventType.ANSWER,
                        agent_name=self.name,
                        data={"content": answer},
                    )
                )
                self.memory.add_user(user_content)
                self.memory.add_assistant(response)
                return AgentResult(answer=answer, events=events, iterations=iterations)

            # Process tool calls
            messages.append(response)
            for tc in response.tool_calls:
                events.append(
                    AgentEvent(
                        type=AgentEventType.TOOL_CALL,
                        agent_name=self.name,
                        data={"tool": tc.name, "arguments": tc.arguments, "id": tc.id},
                    )
                )
                tool = self.registry.get(tc.name)
                if tool:
                    try:
                        result = await tool.execute(**tc.arguments)
                    except Exception as e:
                        result = f"Error executing {tc.name}: {e}"
                else:
                    result = f"Unknown tool: {tc.name}"

                tool_result = ToolResult(
                    tool_call_id=tc.id, name=tc.name, content=result
                )
                messages.append(tool_result)
                events.append(
                    AgentEvent(
                        type=AgentEventType.TOOL_RESULT,
                        agent_name=self.name,
                        data={"tool": tc.name, "result": result, "id": tc.id},
                    )
                )

        events.append(
            AgentEvent(
                type=AgentEventType.ERROR,
                agent_name=self.name,
                data={"message": f"Max iterations ({self.max_iterations}) reached"},
            )
        )
        return AgentResult(
            answer="I was unable to complete the task within the allowed iterations.",
            events=events,
            iterations=iterations,
        )

    async def run_stream(
        self, input_text: str, context: dict[str, Any] | None = None
    ) -> AsyncIterator[AgentEvent]:
        messages: list[Message | AssistantMessage | ToolResult] = list(self.memory.get_messages())
        user_content = input_text
        if context:
            user_content += f"\n\nContext: {context}"
        messages.append(Message(role=Role.USER, content=user_content))

        tools = self.registry.list_tools() or None
        iterations = 0

        while iterations < self.max_iterations:
            iterations += 1
            yield AgentEvent(
                type=AgentEventType.THINKING,
                agent_name=self.name,
                data={"iteration": iterations},
            )

            response = await self.llm.complete(messages, tools=tools, system=self.system_prompt)

            if not response.tool_calls:
                answer = response.content or ""
                # Stream the answer token by token
                async for token_event in self._stream_answer(messages, tools):
                    yield token_event
                yield AgentEvent(
                    type=AgentEventType.ANSWER,
                    agent_name=self.name,
                    data={"content": answer},
                )
                self.memory.add_user(user_content)
                self.memory.add_assistant(response)
                return

            messages.append(response)
            for tc in response.tool_calls:
                yield AgentEvent(
                    type=AgentEventType.TOOL_CALL,
                    agent_name=self.name,
                    data={"tool": tc.name, "arguments": tc.arguments, "id": tc.id},
                )
                tool = self.registry.get(tc.name)
                if tool:
                    try:
                        result = await tool.execute(**tc.arguments)
                    except Exception as e:
                        result = f"Error executing {tc.name}: {e}"
                else:
                    result = f"Unknown tool: {tc.name}"

                tool_result = ToolResult(
                    tool_call_id=tc.id, name=tc.name, content=result
                )
                messages.append(tool_result)
                yield AgentEvent(
                    type=AgentEventType.TOOL_RESULT,
                    agent_name=self.name,
                    data={"tool": tc.name, "result": result, "id": tc.id},
                )

        yield AgentEvent(
            type=AgentEventType.ERROR,
            agent_name=self.name,
            data={"message": f"Max iterations ({self.max_iterations}) reached"},
        )

    async def _stream_answer(
        self,
        messages: list[Message | AssistantMessage | ToolResult],
        tools: list[Any] | None,
    ) -> AsyncIterator[AgentEvent]:
        """Stream the final answer using the LLM's streaming API."""
        try:
            async for token in self.llm.stream(messages, system=self.system_prompt):
                yield AgentEvent(
                    type=AgentEventType.TOKEN,
                    agent_name=self.name,
                    data={"token": token},
                )
        except Exception:
            # If streaming fails, skip — the full answer is still sent as ANSWER event
            pass
