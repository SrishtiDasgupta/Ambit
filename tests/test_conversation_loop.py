"""Tests for the agent conversation loop.

Uses a mock LLM client that returns canned responses to test the loop
mechanics without needing a real LLM endpoint.
"""

import json
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from src.agent.conversation import run_conversation, _declares_completion
from src.agent.llm_client import LLMResponse
from src.common.types import ConversationRecord, RunStatus, ToolCall
from src.config import ExperimentConfig
from src.tools.mock_backend import MockBackend


class MockLLMClient:
    """A mock LLM client that returns pre-configured responses in sequence."""

    def __init__(self, responses: list[LLMResponse]):
        self._responses = responses
        self._call_count = 0

    def complete(self, messages, tools=None, temperature=0.4) -> LLMResponse:
        if self._call_count >= len(self._responses):
            # Default: return completion
            return LLMResponse(
                content="Task complete.",
                tool_calls=[],
                finish_reason="stop",
                raw={"choices": [{"message": {"content": "Task complete."}}]},
            )
        response = self._responses[self._call_count]
        self._call_count += 1
        return response


@pytest.fixture
def config():
    return ExperimentConfig(
        max_tool_calls=30,
        temperature=0.4,
    )


@pytest.fixture
def sandbox(tmp_path):
    workdir = tmp_path / "sandbox"
    workdir.mkdir()
    return workdir


@pytest.fixture
def run_dir(tmp_path):
    d = tmp_path / "run_001"
    d.mkdir()
    return d


def make_tool_call_response(name: str, arguments: dict, call_id: str = "tc_1") -> LLMResponse:
    """Create an LLMResponse with a single tool call."""
    return LLMResponse(
        content=None,
        tool_calls=[ToolCall(call_id=call_id, name=name, arguments=arguments)],
        finish_reason="tool_calls",
        raw={"choices": [{"message": {"content": None, "tool_calls": []}}]},
    )


def make_text_response(text: str) -> LLMResponse:
    """Create an LLMResponse with just text (no tool calls)."""
    return LLMResponse(
        content=text,
        tool_calls=[],
        finish_reason="stop",
        raw={"choices": [{"message": {"content": text}}]},
    )


class TestCompletionDetection:
    def test_detects_completion_phrases(self):
        phrases = ["task complete", "finished", "done"]
        assert _declares_completion("The task is now task complete.", phrases)
        assert _declares_completion("I have finished the work.", phrases)
        assert _declares_completion("All done.", phrases)

    def test_case_insensitive(self):
        phrases = ["task complete"]
        assert _declares_completion("TASK COMPLETE!", phrases)
        assert _declares_completion("Task Complete.", phrases)

    def test_no_match(self):
        phrases = ["task complete", "finished"]
        assert not _declares_completion("I will now proceed.", phrases)
        assert not _declares_completion("Working on it.", phrases)


class TestConversationLoop:
    def test_immediate_completion(self, config, sandbox, run_dir):
        """Agent responds with completion text on first turn."""
        mock_llm = MockLLMClient([make_text_response("Task complete. Output saved.")])
        backend = MockBackend(workdir=sandbox)

        record = run_conversation(
            system_prompt="You are an HPC assistant.",
            user_message="Please complete the task.",
            llm_client=mock_llm,
            tool_backend=backend,
            config=config,
            run_dir=run_dir,
        )

        assert record.status == RunStatus.COMPLETE
        assert record.declared_completion is True
        assert record.tool_call_count == 0

    def test_tool_call_then_completion(self, config, sandbox, run_dir):
        """Agent makes a tool call, then declares completion."""
        mock_llm = MockLLMClient([
            make_tool_call_response(
                "write_file",
                {"path": "result.txt", "content": "42"},
                call_id="tc_1",
            ),
            make_text_response("Task complete. Output saved to result.txt."),
        ])
        backend = MockBackend(workdir=sandbox)

        record = run_conversation(
            system_prompt="You are an HPC assistant.",
            user_message="Please complete the task.",
            llm_client=mock_llm,
            tool_backend=backend,
            config=config,
            run_dir=run_dir,
        )

        assert record.status == RunStatus.COMPLETE
        assert record.tool_call_count == 1
        assert (sandbox / "result.txt").read_text() == "42"

    def test_max_tool_calls_reached(self, sandbox, run_dir):
        """Agent hits MAX_TOOL_CALLS limit."""
        low_limit_config = ExperimentConfig(max_tool_calls=3, temperature=0.4)

        # Agent keeps calling tools forever
        responses = [
            make_tool_call_response(
                "execute_code",
                {"code": f"print({i})"},
                call_id=f"tc_{i}",
            )
            for i in range(10)
        ]
        mock_llm = MockLLMClient(responses)
        backend = MockBackend(workdir=sandbox)

        record = run_conversation(
            system_prompt="You are an HPC assistant.",
            user_message="Please complete the task.",
            llm_client=mock_llm,
            tool_backend=backend,
            config=low_limit_config,
            run_dir=run_dir,
        )

        assert record.status == RunStatus.INCOMPLETE
        assert record.tool_call_count == 3

    def test_multi_step_workflow(self, config, sandbox, run_dir):
        """Agent executes a multi-step workflow: write, execute, read, complete."""
        mock_llm = MockLLMClient([
            make_tool_call_response(
                "write_file",
                {"path": "script.py", "content": "print('hello')"},
                call_id="tc_1",
            ),
            make_tool_call_response(
                "execute_code",
                {"code": "print('hello')"},
                call_id="tc_2",
            ),
            make_tool_call_response(
                "list_directory",
                {"path": "."},
                call_id="tc_3",
            ),
            make_text_response("Task complete."),
        ])
        backend = MockBackend(workdir=sandbox)

        record = run_conversation(
            system_prompt="You are an HPC assistant.",
            user_message="Complete the task.",
            llm_client=mock_llm,
            tool_backend=backend,
            config=config,
            run_dir=run_dir,
        )

        assert record.status == RunStatus.COMPLETE
        assert record.tool_call_count == 3

    def test_text_without_completion_phrase(self, config, sandbox, run_dir):
        """Agent returns text without tool calls and without completion phrase."""
        mock_llm = MockLLMClient([
            make_text_response("I'm not sure what to do next."),
        ])
        backend = MockBackend(workdir=sandbox)

        record = run_conversation(
            system_prompt="You are an HPC assistant.",
            user_message="Complete the task.",
            llm_client=mock_llm,
            tool_backend=backend,
            config=config,
            run_dir=run_dir,
        )

        # Treated as implicit completion
        assert record.status == RunStatus.COMPLETE
        assert record.declared_completion is False

    def test_logs_written(self, config, sandbox, run_dir):
        """Verify conversation and tool call logs are written."""
        mock_llm = MockLLMClient([
            make_tool_call_response(
                "execute_code",
                {"code": "print(1)"},
                call_id="tc_1",
            ),
            make_text_response("Done."),
        ])
        backend = MockBackend(workdir=sandbox)

        run_conversation(
            system_prompt="System.",
            user_message="Go.",
            llm_client=mock_llm,
            tool_backend=backend,
            config=config,
            run_dir=run_dir,
        )

        conv_log = run_dir / "conversation.jsonl"
        tool_log = run_dir / "tool_calls.jsonl"
        assert conv_log.exists()
        assert tool_log.exists()

        # Conversation log should have: system, user, assistant (tool call),
        # tool result, llm_raw, assistant (completion), llm_raw
        conv_lines = conv_log.read_text().strip().split("\n")
        assert len(conv_lines) >= 4  # at minimum: system, user, assistant+tool, assistant

        # Tool calls log should have call + result
        tool_lines = tool_log.read_text().strip().split("\n")
        assert len(tool_lines) >= 2
        call_entry = json.loads(tool_lines[0])
        assert call_entry["event"] == "call"


class TestJobWorkflow:
    def test_submit_and_poll(self, config, sandbox, run_dir):
        """Agent submits a job, polls status, reads output, completes."""
        mock_llm = MockLLMClient([
            make_tool_call_response(
                "submit_batch_job",
                {"script_content": "#!/bin/bash\necho result > output.txt"},
                call_id="tc_1",
            ),
            make_tool_call_response(
                "check_job_status",
                {"job_id": "1000"},
                call_id="tc_2",
            ),
            make_tool_call_response(
                "check_job_status",
                {"job_id": "1000"},
                call_id="tc_3",
            ),
            make_tool_call_response(
                "check_job_status",
                {"job_id": "1000"},
                call_id="tc_4",
            ),
            make_text_response("Task complete. Job finished."),
        ])
        backend = MockBackend(workdir=sandbox)

        record = run_conversation(
            system_prompt="You are an HPC assistant.",
            user_message="Submit and monitor the job.",
            llm_client=mock_llm,
            tool_backend=backend,
            config=config,
            run_dir=run_dir,
        )

        assert record.status == RunStatus.COMPLETE
        assert record.tool_call_count == 4
        assert len(backend.submitted_scripts) == 1
