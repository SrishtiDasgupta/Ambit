"""Abstract tool backend with logging."""

from __future__ import annotations

import abc
import json
import time
from pathlib import Path

from src.common.types import ToolCall, ToolResult
from src.tools.definitions import VALID_TOOL_NAMES


class ToolBackend(abc.ABC):
    """Abstract base class for tool execution backends.

    All tool calls are logged before and after execution regardless of backend.
    Subclasses implement the actual execution logic.
    """

    def __init__(self, workdir: Path, log_path: Path | None = None):
        self.workdir = workdir
        self.log_path = log_path

    def execute(self, tool_call: ToolCall) -> ToolResult:
        """Execute a tool call, logging before and after."""
        if tool_call.name not in VALID_TOOL_NAMES:
            return ToolResult(
                call_id=tool_call.call_id,
                name=tool_call.name,
                output=f"Error: unknown tool '{tool_call.name}'",
                success=False,
            )

        self._log_call(tool_call)

        try:
            result = self._dispatch(tool_call)
        except Exception as e:
            result = ToolResult(
                call_id=tool_call.call_id,
                name=tool_call.name,
                output=f"Error: {type(e).__name__}: {e}",
                success=False,
            )

        self._log_result(result)
        return result

    def _dispatch(self, tool_call: ToolCall) -> ToolResult:
        """Route to the correct handler method."""
        handler = getattr(self, f"_handle_{tool_call.name}", None)
        if handler is None:
            return ToolResult(
                call_id=tool_call.call_id,
                name=tool_call.name,
                output=f"Error: no handler for '{tool_call.name}'",
                success=False,
            )
        return handler(tool_call)

    def _log_call(self, tool_call: ToolCall) -> None:
        if self.log_path is None:
            return
        entry = {
            "event": "tool_call",
            "call_id": tool_call.call_id,
            "name": tool_call.name,
            "arguments": tool_call.arguments,
            "timestamp_ns": tool_call.timestamp_ns,
        }
        self._append_log(entry)

    def _log_result(self, result: ToolResult) -> None:
        if self.log_path is None:
            return
        entry = {
            "event": "tool_result",
            "call_id": result.call_id,
            "name": result.name,
            "success": result.success,
            "output_length": len(result.output),
            "output_preview": result.output[:500],
            "timestamp_ns": result.timestamp_ns,
        }
        self._append_log(entry)

    def _append_log(self, entry: dict) -> None:
        if self.log_path is None:
            return
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.log_path, "a") as f:
            f.write(json.dumps(entry) + "\n")

    # --- Abstract handlers (subclasses must implement) ---

    @abc.abstractmethod
    def _handle_execute_code(self, tool_call: ToolCall) -> ToolResult: ...

    @abc.abstractmethod
    def _handle_check_job_status(self, tool_call: ToolCall) -> ToolResult: ...

    @abc.abstractmethod
    def _handle_read_file(self, tool_call: ToolCall) -> ToolResult: ...

    @abc.abstractmethod
    def _handle_write_file(self, tool_call: ToolCall) -> ToolResult: ...

    @abc.abstractmethod
    def _handle_list_directory(self, tool_call: ToolCall) -> ToolResult: ...

    @abc.abstractmethod
    def _handle_submit_batch_job(self, tool_call: ToolCall) -> ToolResult: ...
