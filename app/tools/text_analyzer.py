from __future__ import annotations

import re
from typing import Any

from app.core.tool import Tool


class TextAnalyzer(Tool):
    name = "text_analyzer"
    description = "Analyze text: count words, sentences, characters, or extract keywords."
    parameters: dict[str, Any] = {
        "type": "object",
        "properties": {
            "text": {
                "type": "string",
                "description": "The text to analyze",
            },
            "operation": {
                "type": "string",
                "enum": ["word_count", "sentence_count", "char_count", "keywords"],
                "description": "The analysis operation to perform",
            },
        },
        "required": ["text", "operation"],
    }

    async def execute(self, text: str, operation: str) -> str:
        if operation == "word_count":
            count = len(text.split())
            return f"Word count: {count}"
        elif operation == "sentence_count":
            sentences = re.split(r"[.!?]+", text)
            count = len([s for s in sentences if s.strip()])
            return f"Sentence count: {count}"
        elif operation == "char_count":
            return f"Character count: {len(text)} (without spaces: {len(text.replace(' ', ''))})"
        elif operation == "keywords":
            words = re.findall(r"\b[a-zA-Z]{4,}\b", text.lower())
            freq: dict[str, int] = {}
            for w in words:
                freq[w] = freq.get(w, 0) + 1
            top = sorted(freq.items(), key=lambda x: x[1], reverse=True)[:10]
            return "Top keywords: " + ", ".join(f"{w} ({c})" for w, c in top)
        return f"Unknown operation: {operation}"
