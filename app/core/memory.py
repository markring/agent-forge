from __future__ import annotations

from app.core.message import AssistantMessage, Message, Role, ToolResult


class ConversationMemory:
    def __init__(self, max_messages: int = 50) -> None:
        self.messages: list[Message | AssistantMessage | ToolResult] = []
        self.max_messages = max_messages

    def add_user(self, content: str) -> None:
        self.messages.append(Message(role=Role.USER, content=content))
        self._trim()

    def add_assistant(self, msg: AssistantMessage) -> None:
        self.messages.append(msg)
        self._trim()

    def add_tool_result(self, result: ToolResult) -> None:
        self.messages.append(result)
        self._trim()

    def get_messages(self) -> list[Message | AssistantMessage | ToolResult]:
        return list(self.messages)

    def clear(self) -> None:
        self.messages.clear()

    def _trim(self) -> None:
        if len(self.messages) > self.max_messages:
            self.messages = self.messages[-self.max_messages :]
