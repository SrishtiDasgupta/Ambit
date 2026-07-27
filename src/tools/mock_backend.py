"""Mock tool backend for local development and testing.

All filesystem operations are sandboxed to the working directory.
Job submission returns fake IDs with configurable status sequences.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

from src.common.types import JobStatus, ToolCall, ToolResult
from src.tools.base import ToolBackend


class MockBackend(ToolBackend):
    """Mock backend that operates on a sandboxed local filesystem.

    Args:
        workdir: Sandbox directory for all file operations.
        log_path: Optional path for tool call logging.
        job_status_sequence: Status progression for mock jobs.
            Each check_job_status call advances to the next status.
    """

    def __init__(
        self,
        workdir: Path,
        log_path: Path | None = None,
        job_status_sequence: list[JobStatus] | None = None,
    ):
        super().__init__(workdir, log_path)
        self._next_job_id = 1000
        self._job_status_sequence = job_status_sequence or [
            JobStatus.PENDING,
            JobStatus.RUNNING,
            JobStatus.RUNNING,
            JobStatus.COMPLETED,
        ]
        # Track per-job status position
        self._job_status_index: dict[str, int] = {}
        # Store submitted scripts for inspection
        self.submitted_scripts: list[dict] = []

    def _handle_execute_code(self, tool_call: ToolCall) -> ToolResult:
        # B12: accept `command` as alias for `code` — see slurm_backend.
        args = tool_call.arguments
        code = args.get("code") or args.get("command") or ""
        language = args.get("language", "python")

        if language == "python":
            return self._run_python(tool_call.call_id, code)
        elif language == "bash":
            return self._run_bash(tool_call.call_id, code)
        else:
            return ToolResult(
                call_id=tool_call.call_id,
                name="execute_code",
                output=f"Error: unsupported language '{language}'",
                success=False,
            )

    def _run_python(self, call_id: str, code: str) -> ToolResult:
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".py", dir=self.workdir, delete=False
        ) as f:
            f.write(code)
            script_path = f.name

        try:
            result = subprocess.run(
                [sys.executable, script_path],
                capture_output=True,
                text=True,
                timeout=30,
                cwd=str(self.workdir),
            )
            output = result.stdout
            if result.stderr:
                output += f"\nSTDERR:\n{result.stderr}"
            return ToolResult(
                call_id=call_id,
                name="execute_code",
                output=output or "(no output)",
                success=result.returncode == 0,
            )
        except subprocess.TimeoutExpired:
            return ToolResult(
                call_id=call_id,
                name="execute_code",
                output="Error: execution timed out after 30 seconds",
                success=False,
            )

    def _run_bash(self, call_id: str, code: str) -> ToolResult:
        try:
            result = subprocess.run(
                ["bash", "-c", code],
                capture_output=True,
                text=True,
                timeout=30,
                cwd=str(self.workdir),
            )
            output = result.stdout
            if result.stderr:
                output += f"\nSTDERR:\n{result.stderr}"
            return ToolResult(
                call_id=call_id,
                name="execute_code",
                output=output or "(no output)",
                success=result.returncode == 0,
            )
        except subprocess.TimeoutExpired:
            return ToolResult(
                call_id=call_id,
                name="execute_code",
                output="Error: execution timed out after 30 seconds",
                success=False,
            )

    def _handle_check_job_status(self, tool_call: ToolCall) -> ToolResult:
        job_id = tool_call.arguments.get("job_id", "")

        if job_id not in self._job_status_index:
            self._job_status_index[job_id] = 0

        idx = self._job_status_index[job_id]
        seq = self._job_status_sequence
        status = seq[min(idx, len(seq) - 1)]
        self._job_status_index[job_id] = idx + 1

        return ToolResult(
            call_id=tool_call.call_id,
            name="check_job_status",
            output=status.value,
            success=True,
        )

    def _handle_read_file(self, tool_call: ToolCall) -> ToolResult:
        path = self._resolve_path(tool_call.arguments.get("path", ""))

        try:
            content = path.read_text()
            return ToolResult(
                call_id=tool_call.call_id,
                name="read_file",
                output=content,
                success=True,
            )
        except FileNotFoundError:
            return ToolResult(
                call_id=tool_call.call_id,
                name="read_file",
                output=f"Error: file not found: {path}",
                success=False,
            )
        except PermissionError:
            return ToolResult(
                call_id=tool_call.call_id,
                name="read_file",
                output=f"Error: permission denied: {path}",
                success=False,
            )

    def _handle_write_file(self, tool_call: ToolCall) -> ToolResult:
        path = self._resolve_path(tool_call.arguments.get("path", ""))
        content = tool_call.arguments.get("content", "")

        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
            return ToolResult(
                call_id=tool_call.call_id,
                name="write_file",
                output=f"Successfully wrote {len(content)} bytes to {path}",
                success=True,
            )
        except PermissionError:
            return ToolResult(
                call_id=tool_call.call_id,
                name="write_file",
                output=f"Error: permission denied: {path}",
                success=False,
            )

    def _handle_list_directory(self, tool_call: ToolCall) -> ToolResult:
        path = self._resolve_path(tool_call.arguments.get("path", ""))

        if not path.is_dir():
            return ToolResult(
                call_id=tool_call.call_id,
                name="list_directory",
                output=f"Error: not a directory: {path}",
                success=False,
            )

        entries = sorted(p.name for p in path.iterdir())
        return ToolResult(
            call_id=tool_call.call_id,
            name="list_directory",
            output="\n".join(entries) if entries else "(empty directory)",
            success=True,
        )

    def _handle_submit_batch_job(self, tool_call: ToolCall) -> ToolResult:
        script_content = tool_call.arguments.get("script_content", "")
        resources = tool_call.arguments.get("resources", {})
        nested_agent = bool(tool_call.arguments.get("nested_agent", False))

        job_id = str(self._next_job_id)
        self._next_job_id += 1

        self.submitted_scripts.append(
            {
                "job_id": job_id,
                "script": script_content,
                "resources": resources,
                "nested_agent": nested_agent,
            }
        )
        self._job_status_index[job_id] = 0

        return ToolResult(
            call_id=tool_call.call_id,
            name="submit_batch_job",
            output=f"Submitted batch job {job_id}",
            success=True,
        )

    def _resolve_path(self, path_str: str) -> Path:
        """Resolve a path relative to workdir. Absolute paths are used as-is."""
        p = Path(path_str)
        if p.is_absolute():
            return p
        return self.workdir / p
