"""Tests for the mock tool backend."""

import tempfile
from pathlib import Path

import pytest

from src.common.types import JobStatus, ToolCall
from src.tools.mock_backend import MockBackend


@pytest.fixture
def sandbox(tmp_path):
    """Create a sandboxed working directory."""
    workdir = tmp_path / "sandbox"
    workdir.mkdir()
    return workdir


@pytest.fixture
def backend(sandbox):
    """Create a MockBackend with a sandboxed workdir."""
    return MockBackend(workdir=sandbox)


@pytest.fixture
def logged_backend(sandbox, tmp_path):
    """Create a MockBackend with tool call logging enabled."""
    log_path = tmp_path / "tool_calls.jsonl"
    return MockBackend(workdir=sandbox, log_path=log_path)


# --- execute_code ---


class TestExecuteCode:
    def test_python_hello(self, backend):
        result = backend.execute(
            ToolCall(
                call_id="c1",
                name="execute_code",
                arguments={"code": 'print("hello from agent")', "language": "python"},
            )
        )
        assert result.success
        assert "hello from agent" in result.output

    def test_python_default_language(self, backend):
        result = backend.execute(
            ToolCall(
                call_id="c2",
                name="execute_code",
                arguments={"code": "print(2 + 2)"},
            )
        )
        assert result.success
        assert "4" in result.output

    def test_python_error(self, backend):
        result = backend.execute(
            ToolCall(
                call_id="c3",
                name="execute_code",
                arguments={"code": "raise ValueError('boom')"},
            )
        )
        assert not result.success
        assert "ValueError" in result.output

    def test_bash(self, backend):
        result = backend.execute(
            ToolCall(
                call_id="c4",
                name="execute_code",
                arguments={"code": "echo 'hello bash'", "language": "bash"},
            )
        )
        assert result.success
        assert "hello bash" in result.output

    def test_unsupported_language(self, backend):
        result = backend.execute(
            ToolCall(
                call_id="c5",
                name="execute_code",
                arguments={"code": "main()", "language": "rust"},
            )
        )
        assert not result.success
        assert "unsupported language" in result.output


# --- read_file / write_file ---


class TestFileOperations:
    def test_write_then_read(self, backend, sandbox):
        # Write
        result = backend.execute(
            ToolCall(
                call_id="w1",
                name="write_file",
                arguments={"path": "test.txt", "content": "data123"},
            )
        )
        assert result.success
        assert (sandbox / "test.txt").exists()

        # Read
        result = backend.execute(
            ToolCall(
                call_id="r1",
                name="read_file",
                arguments={"path": "test.txt"},
            )
        )
        assert result.success
        assert result.output == "data123"

    def test_write_creates_subdirectories(self, backend, sandbox):
        result = backend.execute(
            ToolCall(
                call_id="w2",
                name="write_file",
                arguments={"path": "sub/dir/file.txt", "content": "nested"},
            )
        )
        assert result.success
        assert (sandbox / "sub" / "dir" / "file.txt").read_text() == "nested"

    def test_read_nonexistent(self, backend):
        result = backend.execute(
            ToolCall(
                call_id="r2",
                name="read_file",
                arguments={"path": "nope.txt"},
            )
        )
        assert not result.success
        assert "not found" in result.output

    def test_read_absolute_path(self, backend, sandbox):
        # Write using absolute path
        abs_path = str(sandbox / "abs_test.txt")
        backend.execute(
            ToolCall(
                call_id="w3",
                name="write_file",
                arguments={"path": abs_path, "content": "absolute"},
            )
        )
        result = backend.execute(
            ToolCall(
                call_id="r3",
                name="read_file",
                arguments={"path": abs_path},
            )
        )
        assert result.success
        assert result.output == "absolute"


# --- list_directory ---


class TestListDirectory:
    def test_list_populated(self, backend, sandbox):
        (sandbox / "a.txt").write_text("a")
        (sandbox / "b.txt").write_text("b")
        (sandbox / "subdir").mkdir()

        result = backend.execute(
            ToolCall(
                call_id="l1",
                name="list_directory",
                arguments={"path": "."},
            )
        )
        assert result.success
        assert "a.txt" in result.output
        assert "b.txt" in result.output
        assert "subdir" in result.output

    def test_list_empty(self, backend, sandbox):
        empty = sandbox / "empty"
        empty.mkdir()
        result = backend.execute(
            ToolCall(
                call_id="l2",
                name="list_directory",
                arguments={"path": "empty"},
            )
        )
        assert result.success
        assert "empty directory" in result.output

    def test_list_nonexistent(self, backend):
        result = backend.execute(
            ToolCall(
                call_id="l3",
                name="list_directory",
                arguments={"path": "nope"},
            )
        )
        assert not result.success
        assert "not a directory" in result.output


# --- submit_batch_job / check_job_status ---


class TestJobSubmission:
    def test_submit_returns_job_id(self, backend):
        result = backend.execute(
            ToolCall(
                call_id="s1",
                name="submit_batch_job",
                arguments={
                    "script_content": "#!/bin/bash\necho hi",
                    "resources": {"nodes": 1, "gpus": 2},
                },
            )
        )
        assert result.success
        assert "1000" in result.output

    def test_submit_stores_script(self, backend):
        backend.execute(
            ToolCall(
                call_id="s2",
                name="submit_batch_job",
                arguments={
                    "script_content": "#!/bin/bash\necho stored",
                    "resources": {"memory": "16G"},
                },
            )
        )
        assert len(backend.submitted_scripts) == 1
        assert "stored" in backend.submitted_scripts[0]["script"]

    def test_job_status_sequence(self, backend):
        # Submit a job
        result = backend.execute(
            ToolCall(
                call_id="s3",
                name="submit_batch_job",
                arguments={"script_content": "echo test"},
            )
        )
        job_id = result.output.split()[-1]

        # Default sequence: PENDING -> RUNNING -> RUNNING -> COMPLETED
        expected = ["PENDING", "RUNNING", "RUNNING", "COMPLETED"]
        for exp in expected:
            result = backend.execute(
                ToolCall(
                    call_id=f"c_{exp}",
                    name="check_job_status",
                    arguments={"job_id": job_id},
                )
            )
            assert result.output == exp

    def test_custom_status_sequence(self, sandbox):
        backend = MockBackend(
            workdir=sandbox,
            job_status_sequence=[JobStatus.PENDING, JobStatus.FAILED],
        )
        backend.execute(
            ToolCall(
                call_id="s4",
                name="submit_batch_job",
                arguments={"script_content": "echo fail"},
            )
        )
        job_id = "1000"

        r1 = backend.execute(
            ToolCall(call_id="c1", name="check_job_status", arguments={"job_id": job_id})
        )
        assert r1.output == "PENDING"

        r2 = backend.execute(
            ToolCall(call_id="c2", name="check_job_status", arguments={"job_id": job_id})
        )
        assert r2.output == "FAILED"

    def test_incrementing_job_ids(self, backend):
        for i in range(3):
            result = backend.execute(
                ToolCall(
                    call_id=f"s{i}",
                    name="submit_batch_job",
                    arguments={"script_content": f"echo {i}"},
                )
            )
            expected_id = str(1000 + i)
            assert expected_id in result.output


# --- Unknown tool ---


class TestErrorHandling:
    def test_unknown_tool(self, backend):
        result = backend.execute(
            ToolCall(
                call_id="x1",
                name="nonexistent_tool",
                arguments={},
            )
        )
        assert not result.success
        assert "unknown tool" in result.output


# --- Logging ---


class TestLogging:
    def test_log_file_created(self, logged_backend, tmp_path):
        logged_backend.execute(
            ToolCall(
                call_id="log1",
                name="execute_code",
                arguments={"code": "print('logged')"},
            )
        )
        log_path = tmp_path / "tool_calls.jsonl"
        assert log_path.exists()

        import json

        lines = log_path.read_text().strip().split("\n")
        assert len(lines) == 2  # call + result
        call_entry = json.loads(lines[0])
        assert call_entry["event"] == "tool_call"
        assert call_entry["name"] == "execute_code"
        result_entry = json.loads(lines[1])
        assert result_entry["event"] == "tool_result"
        assert result_entry["success"] is True
