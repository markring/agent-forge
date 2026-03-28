from __future__ import annotations

import pytest

from app.core.agent import Agent, AgentResult
from app.core.llm import LLMProvider
from app.core.message import AssistantMessage, Message, ToolCall, ToolResult
from app.core.tool import Tool
from app.tools.calculator import Calculator
from app.tools.text_analyzer import TextAnalyzer


class MockLLM(LLMProvider):
    """Mock LLM that returns predefined responses."""

    def __init__(self, responses: list[AssistantMessage]) -> None:
        self._responses = list(responses)
        self._call_count = 0

    async def complete(self, messages, tools=None, system=None):
        response = self._responses[self._call_count]
        self._call_count += 1
        return response

    async def stream(self, messages, tools=None, system=None):
        response = self._responses[self._call_count]
        self._call_count += 1
        if response.content:
            yield response.content


class TestCalculator:
    @pytest.mark.asyncio
    async def test_basic_math(self):
        calc = Calculator()
        assert await calc.execute(expression="2 + 3") == "5"
        assert await calc.execute(expression="10 * 5") == "50"
        assert await calc.execute(expression="2 ** 8") == "256"

    @pytest.mark.asyncio
    async def test_complex_expression(self):
        calc = Calculator()
        result = await calc.execute(expression="(42 * 17) + (99 / 3)")
        assert result == "747"

    @pytest.mark.asyncio
    async def test_invalid_expression(self):
        calc = Calculator()
        result = await calc.execute(expression="import os")
        assert "Error" in result

    def test_schema(self):
        calc = Calculator()
        schema = calc.to_openai_schema()
        assert schema["function"]["name"] == "calculator"
        assert "expression" in schema["function"]["parameters"]["properties"]


class TestTextAnalyzer:
    @pytest.mark.asyncio
    async def test_word_count(self):
        ta = TextAnalyzer()
        result = await ta.execute(text="hello world foo bar", operation="word_count")
        assert "4" in result

    @pytest.mark.asyncio
    async def test_sentence_count(self):
        ta = TextAnalyzer()
        result = await ta.execute(text="Hello. World! How are you?", operation="sentence_count")
        assert "3" in result

    @pytest.mark.asyncio
    async def test_char_count(self):
        ta = TextAnalyzer()
        result = await ta.execute(text="hello", operation="char_count")
        assert "5" in result

    @pytest.mark.asyncio
    async def test_keywords(self):
        ta = TextAnalyzer()
        result = await ta.execute(
            text="agent agent agent workflow workflow platform", operation="keywords"
        )
        assert "agent" in result


class TestAgent:
    @pytest.mark.asyncio
    async def test_simple_response(self):
        llm = MockLLM([AssistantMessage(content="Hello! I'm here to help.")])
        agent = Agent(name="test", system_prompt="You are helpful.", llm=llm)

        result = await agent.run("Hi there")
        assert isinstance(result, AgentResult)
        assert result.answer == "Hello! I'm here to help."
        assert result.iterations == 1

    @pytest.mark.asyncio
    async def test_tool_use(self):
        llm = MockLLM([
            # First call: LLM decides to use calculator
            AssistantMessage(
                content=None,
                tool_calls=[
                    ToolCall(id="call_1", name="calculator", arguments={"expression": "2 + 2"})
                ],
            ),
            # Second call: LLM gives final answer
            AssistantMessage(content="The result of 2 + 2 is 4."),
        ])

        agent = Agent(
            name="test",
            system_prompt="You are helpful.",
            llm=llm,
            tools=[Calculator()],
        )

        result = await agent.run("What is 2 + 2?")
        assert result.answer == "The result of 2 + 2 is 4."
        assert result.iterations == 2
        assert len(result.events) == 3  # tool_call, tool_result, answer

    @pytest.mark.asyncio
    async def test_max_iterations(self):
        # LLM always wants to call tools, never gives a final answer
        responses = [
            AssistantMessage(
                content=None,
                tool_calls=[
                    ToolCall(id=f"call_{i}", name="calculator", arguments={"expression": "1+1"})
                ],
            )
            for i in range(15)
        ]
        llm = MockLLM(responses)

        agent = Agent(
            name="test",
            system_prompt="You are helpful.",
            llm=llm,
            tools=[Calculator()],
            max_iterations=3,
        )

        result = await agent.run("Loop forever")
        assert result.iterations == 3
        assert "unable to complete" in result.answer.lower()

    @pytest.mark.asyncio
    async def test_stream(self):
        llm = MockLLM([AssistantMessage(content="Streamed response")])
        agent = Agent(name="test", system_prompt="You are helpful.", llm=llm)

        events = []
        async for event in agent.run_stream("Hello"):
            events.append(event)

        # Expect thinking + token stream + answer events
        event_types = [e.type.value for e in events]
        assert "thinking" in event_types
        assert event_types[-1] == "answer"
        assert events[-1].data["content"] == "Streamed response"


class TestToolRegistry:
    def test_register_and_list(self):
        from app.core.tool import ToolRegistry

        registry = ToolRegistry()
        registry.register(Calculator())
        registry.register(TextAnalyzer())

        assert len(registry.list_tools()) == 2
        assert registry.get("calculator") is not None
        assert registry.get("nonexistent") is None

    def test_openai_schemas(self):
        from app.core.tool import ToolRegistry

        registry = ToolRegistry()
        registry.register(Calculator())

        schemas = registry.openai_schemas()
        assert len(schemas) == 1
        assert schemas[0]["type"] == "function"
        assert schemas[0]["function"]["name"] == "calculator"
