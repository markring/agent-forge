from __future__ import annotations

import json
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from typing import Any

from app.core.message import AssistantMessage, Message, Role, ToolCall, ToolResult
from app.core.tool import Tool


class LLMProvider(ABC):
    @abstractmethod
    async def complete(
        self,
        messages: list[Message | ToolResult],
        tools: list[Tool] | None = None,
        system: str | None = None,
    ) -> AssistantMessage:
        ...

    @abstractmethod
    async def stream(
        self,
        messages: list[Message | ToolResult],
        tools: list[Tool] | None = None,
        system: str | None = None,
    ) -> AsyncIterator[str]:
        ...


class OpenAIProvider(LLMProvider):
    def __init__(self, api_key: str, model: str = "gpt-4o-mini") -> None:
        from openai import AsyncOpenAI

        self.client = AsyncOpenAI(api_key=api_key)
        self.model = model

    def _build_messages(
        self, messages: list[Message | ToolResult], system: str | None
    ) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        if system:
            result.append({"role": "system", "content": system})
        for msg in messages:
            if isinstance(msg, ToolResult):
                result.append(
                    {
                        "role": "tool",
                        "tool_call_id": msg.tool_call_id,
                        "content": msg.content,
                    }
                )
            elif isinstance(msg, AssistantMessage):
                entry: dict[str, Any] = {"role": "assistant"}
                if msg.content:
                    entry["content"] = msg.content
                if msg.tool_calls:
                    entry["tool_calls"] = [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.name,
                                "arguments": json.dumps(tc.arguments),
                            },
                        }
                        for tc in msg.tool_calls
                    ]
                result.append(entry)
            else:
                result.append({"role": msg.role.value, "content": msg.content})
        return result

    async def complete(
        self,
        messages: list[Message | ToolResult],
        tools: list[Tool] | None = None,
        system: str | None = None,
    ) -> AssistantMessage:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": self._build_messages(messages, system),
        }
        if tools:
            kwargs["tools"] = [t.to_openai_schema() for t in tools]

        response = await self.client.chat.completions.create(**kwargs)
        choice = response.choices[0]
        msg = choice.message

        tool_calls = []
        if msg.tool_calls:
            for tc in msg.tool_calls:
                tool_calls.append(
                    ToolCall(
                        id=tc.id,
                        name=tc.function.name,
                        arguments=json.loads(tc.function.arguments),
                    )
                )

        return AssistantMessage(content=msg.content, tool_calls=tool_calls)

    async def stream(
        self,
        messages: list[Message | ToolResult],
        tools: list[Tool] | None = None,
        system: str | None = None,
    ) -> AsyncIterator[str]:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": self._build_messages(messages, system),
            "stream": True,
        }
        if tools:
            kwargs["tools"] = [t.to_openai_schema() for t in tools]

        response = await self.client.chat.completions.create(**kwargs)
        async for chunk in response:
            delta = chunk.choices[0].delta if chunk.choices else None
            if delta and delta.content:
                yield delta.content


class AnthropicProvider(LLMProvider):
    def __init__(self, api_key: str, model: str = "claude-sonnet-4-20250514") -> None:
        from anthropic import AsyncAnthropic

        self.client = AsyncAnthropic(api_key=api_key)
        self.model = model

    def _build_messages(
        self, messages: list[Message | ToolResult]
    ) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        for msg in messages:
            if isinstance(msg, ToolResult):
                result.append(
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "tool_result",
                                "tool_use_id": msg.tool_call_id,
                                "content": msg.content,
                            }
                        ],
                    }
                )
            elif isinstance(msg, AssistantMessage):
                content: list[dict[str, Any]] = []
                if msg.content:
                    content.append({"type": "text", "text": msg.content})
                for tc in msg.tool_calls:
                    content.append(
                        {
                            "type": "tool_use",
                            "id": tc.id,
                            "name": tc.name,
                            "input": tc.arguments,
                        }
                    )
                result.append({"role": "assistant", "content": content})
            elif msg.role == Role.SYSTEM:
                continue  # system handled separately
            else:
                result.append({"role": msg.role.value, "content": msg.content})
        return result

    async def complete(
        self,
        messages: list[Message | ToolResult],
        tools: list[Tool] | None = None,
        system: str | None = None,
    ) -> AssistantMessage:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": 4096,
            "messages": self._build_messages(messages),
        }
        if system:
            kwargs["system"] = system
        if tools:
            kwargs["tools"] = [t.to_anthropic_schema() for t in tools]

        response = await self.client.messages.create(**kwargs)

        content_text = ""
        tool_calls = []
        for block in response.content:
            if block.type == "text":
                content_text += block.text
            elif block.type == "tool_use":
                tool_calls.append(
                    ToolCall(id=block.id, name=block.name, arguments=block.input)
                )

        return AssistantMessage(
            content=content_text or None, tool_calls=tool_calls
        )

    async def stream(
        self,
        messages: list[Message | ToolResult],
        tools: list[Tool] | None = None,
        system: str | None = None,
    ) -> AsyncIterator[str]:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": 4096,
            "messages": self._build_messages(messages),
        }
        if system:
            kwargs["system"] = system
        if tools:
            kwargs["tools"] = [t.to_anthropic_schema() for t in tools]

        async with self.client.messages.stream(**kwargs) as stream:
            async for text in stream.text_stream:
                yield text


def create_provider(provider: str, **kwargs: Any) -> LLMProvider:
    if provider == "openai":
        return OpenAIProvider(**kwargs)
    elif provider == "anthropic":
        return AnthropicProvider(**kwargs)
    raise ValueError(f"Unknown LLM provider: {provider}")
