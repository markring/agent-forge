from __future__ import annotations

from app.core.agent import Agent
from app.core.llm import LLMProvider
from app.core.tool import Tool
from app.tools.calculator import Calculator
from app.tools.text_analyzer import TextAnalyzer

SYSTEM_PROMPT = """You are an Executor Agent. Your role is to carry out a specific step in a larger plan.

You will receive:
- The step to execute
- Context from previous steps (if any)
- The original goal for reference

Execute the step thoroughly and produce a clear, complete output. Use your tools when they would help. If the step is unclear, do your best with the information available and note any assumptions."""


def create_executor(llm: LLMProvider, extra_tools: list[Tool] | None = None) -> Agent:
    tools: list[Tool] = [Calculator(), TextAnalyzer()]
    if extra_tools:
        tools.extend(extra_tools)

    return Agent(
        name="executor",
        system_prompt=SYSTEM_PROMPT,
        llm=llm,
        tools=tools,
    )
