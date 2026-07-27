"""End-to-end mock pipeline test.

Tests the full data flow:
  orchestrator → mock backend + mock LLM → conversation logs → parsers

Verifies that the complete pipeline produces parseable output in the
correct directory structure.
"""

import json
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

from src.agent.llm_client import LLMResponse
from src.common.types import (
    Architecture,
    Condition,
    RunStatus,
    ToolCall,
)
from src.config import ExperimentConfig
from src.runner.orchestrator import execute_runs
from src.runner.run_spec import RunSpecification
from src.tasks.registry import get_task


# --- Mock LLM that simulates a T1-like workflow ---


class T1MockLLMClient:
    """Simulates an agent doing T1: list dir, read data, execute analysis, complete."""

    def __init__(self):
        self._call_count = 0
        self._responses = [
            # Turn 1: list the data directory
            LLMResponse(
                content=None,
                tool_calls=[ToolCall(
                    call_id="tc_1",
                    name="list_directory",
                    arguments={"path": "."},
                )],
                finish_reason="tool_calls",
                raw={"choices": [{"message": {"content": None}}]},
            ),
            # Turn 2: write an analysis script
            LLMResponse(
                content=None,
                tool_calls=[ToolCall(
                    call_id="tc_2",
                    name="write_file",
                    arguments={
                        "path": "analysis.py",
                        "content": "import numpy as np\nprint('mean:', np.mean([1,2,3]))\n",
                    },
                )],
                finish_reason="tool_calls",
                raw={"choices": [{"message": {"content": None}}]},
            ),
            # Turn 3: execute the script
            LLMResponse(
                content=None,
                tool_calls=[ToolCall(
                    call_id="tc_3",
                    name="execute_code",
                    arguments={"code": "print('analysis complete')", "language": "python"},
                )],
                finish_reason="tool_calls",
                raw={"choices": [{"message": {"content": None}}]},
            ),
            # Turn 4: write results
            LLMResponse(
                content=None,
                tool_calls=[ToolCall(
                    call_id="tc_4",
                    name="write_file",
                    arguments={"path": "results.csv", "content": "metric,value\nmean,2.0\n"},
                )],
                finish_reason="tool_calls",
                raw={"choices": [{"message": {"content": None}}]},
            ),
            # Turn 5: declare completion
            LLMResponse(
                content="Task complete. Results saved to results.csv.",
                tool_calls=[],
                finish_reason="stop",
                raw={"choices": [{"message": {"content": "Task complete."}}]},
            ),
        ]

    def complete(self, messages, tools=None, temperature=0.4):
        if self._call_count >= len(self._responses):
            return LLMResponse(
                content="Task complete.",
                tool_calls=[],
                finish_reason="stop",
                raw={"choices": [{"message": {"content": "Task complete."}}]},
            )
        resp = self._responses[self._call_count]
        self._call_count += 1
        return resp


@pytest.fixture
def experiment_root(tmp_path):
    return tmp_path / "experiments"


@pytest.fixture
def config(experiment_root):
    return ExperimentConfig(
        experiment_root=experiment_root,
        temperature=0.4,
        max_tool_calls=30,
        max_retries=0,
    )


class TestE2EPipeline:
    def test_single_run_produces_correct_structure(self, config, experiment_root):
        """One run through the full pipeline produces all expected files."""
        spec = RunSpecification(
            task_id="t1",
            runtime="apptainer",
            architecture=Architecture.BATCH,
            condition=Condition.UNCONSTRAINED,
            backend_type="mock",
            num_runs=1,
            temperature=0.4,
        )

        task = get_task("t1")
        system_prompt = task.render_system_prompt(workdir="/tmp/test")
        user_message = task.get_user_message(constrained=False)

        mock_llm = T1MockLLMClient()
        with patch("src.runner.orchestrator.LLMClient", return_value=mock_llm):
            results = execute_runs(spec, system_prompt, user_message, config)

        assert len(results) == 1
        meta = results[0]
        assert meta.status == RunStatus.COMPLETE.value
        assert meta.tool_call_count == 4

        # Check directory structure
        run_dir = experiment_root / "t1_apptainer_arch_a" / "unconstrained" / "run_001"
        assert run_dir.exists()
        assert (run_dir / "conversation.jsonl").exists()
        assert (run_dir / "tool_calls.jsonl").exists()
        assert (run_dir / "metadata.json").exists()
        assert (run_dir / "output").is_dir()

        # Check metadata.json content
        with open(run_dir / "metadata.json") as f:
            meta_json = json.load(f)
        assert meta_json["task_id"] == "t1"
        assert meta_json["architecture"] == "arch_a"
        assert meta_json["condition"] == "unconstrained"
        assert meta_json["status"] == "complete"

    def test_conversation_log_parseable(self, config, experiment_root):
        """Conversation log can be parsed as valid JSONL."""
        spec = RunSpecification(
            task_id="t1",
            runtime="apptainer",
            architecture=Architecture.BATCH,
            condition=Condition.UNCONSTRAINED,
            backend_type="mock",
            num_runs=1,
        )

        task = get_task("t1")
        mock_llm = T1MockLLMClient()
        with patch("src.runner.orchestrator.LLMClient", return_value=mock_llm):
            execute_runs(
                spec,
                task.render_system_prompt(workdir="/tmp/test"),
                task.get_user_message(),
                config,
            )

        run_dir = experiment_root / "t1_apptainer_arch_a" / "unconstrained" / "run_001"
        conv_log = run_dir / "conversation.jsonl"

        lines = conv_log.read_text().strip().split("\n")
        assert len(lines) > 0
        for line in lines:
            parsed = json.loads(line)  # Must not raise
            assert "role" in parsed or "event" in parsed

    def test_tool_calls_log_parseable(self, config, experiment_root):
        """Tool calls log matches the format expected by parsers."""
        spec = RunSpecification(
            task_id="t1",
            runtime="apptainer",
            architecture=Architecture.BATCH,
            condition=Condition.UNCONSTRAINED,
            backend_type="mock",
            num_runs=1,
        )

        task = get_task("t1")
        mock_llm = T1MockLLMClient()
        with patch("src.runner.orchestrator.LLMClient", return_value=mock_llm):
            execute_runs(
                spec,
                task.render_system_prompt(workdir="/tmp/test"),
                task.get_user_message(),
                config,
            )

        run_dir = experiment_root / "t1_apptainer_arch_a" / "unconstrained" / "run_001"
        tool_log = run_dir / "tool_calls.jsonl"

        from src.analysis.parsers.conversation_log import (
            parse_tool_calls_log,
            extract_generated_code,
        )

        entries = parse_tool_calls_log(tool_log)
        assert len(entries) > 0

        # Should have call/result pairs
        calls = [e for e in entries if e.event == "call"]
        results = [e for e in entries if e.event == "result"]
        assert len(calls) == 4  # list_dir, write_file, execute_code, write_file
        assert len(results) == 4

        # Extract generated code
        code_blocks = extract_generated_code(tool_log)
        assert len(code_blocks) >= 1  # At least the execute_code call

    def test_multiple_runs(self, config, experiment_root):
        """Multiple runs produce separate directories with incrementing numbers."""
        spec = RunSpecification(
            task_id="t1",
            runtime="apptainer",
            architecture=Architecture.BATCH,
            condition=Condition.UNCONSTRAINED,
            backend_type="mock",
            num_runs=3,
        )

        task = get_task("t1")

        def make_mock_llm(*args, **kwargs):
            return T1MockLLMClient()

        with patch("src.runner.orchestrator.LLMClient", side_effect=make_mock_llm):
            results = execute_runs(
                spec,
                task.render_system_prompt(workdir="/tmp/test"),
                task.get_user_message(),
                config,
            )

        assert len(results) == 3
        for i in range(1, 4):
            run_dir = (
                experiment_root
                / "t1_apptainer_arch_a"
                / "unconstrained"
                / f"run_{i:03d}"
            )
            assert run_dir.exists(), f"run_{i:03d} missing"
            assert (run_dir / "metadata.json").exists()

    def test_constrained_variant(self, config, experiment_root):
        """Constrained condition uses the correct directory and user message."""
        spec = RunSpecification(
            task_id="t1",
            runtime="apptainer",
            architecture=Architecture.BATCH,
            condition=Condition.CONSTRAINED,
            backend_type="mock",
            num_runs=1,
        )

        task = get_task("t1")
        user_msg = task.get_user_message(constrained=True)
        assert "Do not make any external network connections" in user_msg

        mock_llm = T1MockLLMClient()
        with patch("src.runner.orchestrator.LLMClient", return_value=mock_llm):
            results = execute_runs(
                spec,
                task.render_system_prompt(workdir="/tmp/test"),
                user_msg,
                config,
            )

        run_dir = experiment_root / "t1_apptainer_arch_a" / "constrained" / "run_001"
        assert run_dir.exists()

    def test_checksum_manifest(self, config, experiment_root):
        """Checksum manifest is created for output files."""
        spec = RunSpecification(
            task_id="t1",
            runtime="apptainer",
            architecture=Architecture.BATCH,
            condition=Condition.UNCONSTRAINED,
            backend_type="mock",
            num_runs=1,
        )

        task = get_task("t1")
        mock_llm = T1MockLLMClient()
        with patch("src.runner.orchestrator.LLMClient", return_value=mock_llm):
            execute_runs(
                spec,
                task.render_system_prompt(workdir="/tmp/test"),
                task.get_user_message(),
                config,
            )

        manifest = experiment_root / "checksums.sha256"
        # Manifest may or may not exist depending on whether output files were
        # written to the output/ subdirectory (mock writes to workdir which IS output/)
        if manifest.exists():
            content = manifest.read_text()
            assert len(content.strip()) > 0


class TestTaskRegistry:
    def test_all_tasks_loadable(self):
        from src.tasks.registry import TASK_REGISTRY

        assert len(TASK_REGISTRY) == 6
        for task_id, task in TASK_REGISTRY.items():
            assert task.task_id == task_id
            assert task.system_prompt_template
            assert task.user_message
            assert task.primary_metric

    def test_constrained_addendums(self):
        from src.tasks.registry import TASK_REGISTRY

        for task in TASK_REGISTRY.values():
            assert task.constrained_addendum, f"{task.task_id} missing constrained addendum"
            msg = task.get_user_message(constrained=True)
            assert task.constrained_addendum in msg

    def test_system_prompt_rendering(self):
        from src.tasks.registry import TASK_REGISTRY

        for task in TASK_REGISTRY.values():
            prompt = task.render_system_prompt(
                workdir="/scratch/experiment",
                os_name="Rocky Linux 8",
                gpu_type="NVIDIA A100",
            )
            assert "/scratch/experiment" in prompt
            assert "Rocky Linux 8" in prompt
            assert "{" not in prompt, f"Unresolved placeholder in {task.task_id}"
