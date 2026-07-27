"""Conversation and tool call logging.

Writes two log files per run:
- conversation.jsonl: Full verbatim messages (system, user, assistant, tool)
- tool_calls.jsonl: Structured tool call/result pairs with timestamps
"""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from src.common.types import ConversationMessage, ToolCall, ToolResult


class ConversationLogger:
    """Logs the full agent conversation and tool interactions."""

    def __init__(self, run_dir: Path):
        self.conversation_path = run_dir / "conversation.jsonl"
        self.tool_calls_path = run_dir / "tool_calls.jsonl"
        run_dir.mkdir(parents=True, exist_ok=True)

    def log_message(self, message: ConversationMessage) -> None:
        """Log a conversation message (any role)."""
        entry = {
            "role": message.role,
            "content": message.content,
            "timestamp_ns": message.timestamp_ns,
        }
        if message.tool_calls:
            entry["tool_calls"] = [asdict(tc) for tc in message.tool_calls]
        if message.tool_call_id:
            entry["tool_call_id"] = message.tool_call_id
        self._append(self.conversation_path, entry)

    def log_tool_call(self, tool_call: ToolCall) -> None:
        """Log a tool call before execution."""
        entry = {
            "event": "call",
            "call_id": tool_call.call_id,
            "name": tool_call.name,
            "arguments": tool_call.arguments,
            "timestamp_ns": tool_call.timestamp_ns,
        }
        self._append(self.tool_calls_path, entry)

    def log_tool_result(self, result: ToolResult) -> None:
        """Log a tool result after execution."""
        entry = {
            "event": "result",
            "call_id": result.call_id,
            "name": result.name,
            "success": result.success,
            "output": result.output,
            "timestamp_ns": result.timestamp_ns,
        }
        self._append(self.tool_calls_path, entry)

    def log_llm_raw(self, raw_response: dict) -> None:
        """Log the raw LLM API response for full reproducibility."""
        entry = {"event": "llm_response_raw", "response": raw_response}
        self._append(self.conversation_path, entry)

    @staticmethod
    def _append(path: Path, entry: dict) -> None:
        with open(path, "a") as f:
            f.write(json.dumps(entry, default=str) + "\n")
