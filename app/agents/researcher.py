from __future__ import annotations

from app.core.agent import Agent
from app.core.llm import LLMProvider
from app.core.tool import Tool
from app.tools.text_analyzer import TextAnalyzer

SYSTEM_PROMPT = """You are a Research Agent. Your role is to gather information, analyze data, and provide factual summaries.

When given a research task:
1. Identify what information is needed
2. Use your available tools to analyze any provided text
3. Synthesize findings into a clear, factual summary
4. Cite specific data points and statistics when available

Be thorough but concise. Stick to facts and evidence. Flag any uncertainties or gaps in the available information."""


def create_researcher(llm: LLMProvider, extra_tools: list[Tool] | None = None) -> Agent:
    tools: list[Tool] = [TextAnalyzer()]
    if extra_tools:
        tools.extend(extra_tools)

    return Agent(
        name="researcher",
        system_prompt=SYSTEM_PROMPT,
        llm=llm,
        tools=tools,
    )
