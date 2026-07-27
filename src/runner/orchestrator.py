"""Experiment orchestrator.

Manages multiple runs of the agent conversation loop:
- Creates run directories
- Instantiates tool backends
- Runs the conversation loop
- Writes metadata and checksums
- Handles retries for failed runs
"""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path

from src.agent.conversation import run_conversation
from src.agent.llm_client import LLMClient
from src.common.types import RunMetadata, RunStatus
from src.config import ExperimentConfig
from src.runner.checksum import checksum_run_outputs
from src.runner.directory import create_run_directory, find_next_run_number
from src.runner.run_spec import RunSpecification
from src.tools.factory import create_backend

logger = logging.getLogger(__name__)


def execute_runs(
    spec: RunSpecification,
    system_prompt: str,
    user_message: str,
    config: ExperimentConfig,
) -> list[RunMetadata]:
    """Execute a batch of experiment runs per the specification.

    Args:
        spec: Run specification (task, architecture, condition, num_runs, etc.).
        system_prompt: Rendered system prompt for this task.
        user_message: User instruction.
        config: Experiment configuration.

    Returns:
        List of RunMetadata for all completed runs (including failed ones).
    """
    llm_client = LLMClient(
        api_base=config.llm_api_base,
        api_key=config.llm_api_key,
        model=spec.model_id or config.llm_model_id,
        timeout=config.llm_timeout_seconds,
        max_retries=config.llm_max_retries,
    )

    # Override temperature from spec if provided
    run_config = config
    if spec.temperature != config.temperature:
        # Create a modified config for this batch
        import dataclasses

        run_config = dataclasses.replace(config, temperature=spec.temperature)

    manifest_path = config.experiment_root / "checksums.sha256"
    start_run = find_next_run_number(
        config.experiment_root,
        spec.task_id,
        spec.runtime,
        spec.architecture,
        spec.condition,
    )

    results: list[RunMetadata] = []

    for i in range(spec.num_runs):
        run_number = start_run + i
        run_id = f"{spec.task_id}_{spec.runtime}_{spec.architecture.value}_{spec.condition.value}_run_{run_number:03d}"

        logger.info(
            "Starting run %d/%d: %s", i + 1, spec.num_runs, run_id
        )

        metadata = _execute_single_run(
            run_id=run_id,
            run_number=run_number,
            spec=spec,
            system_prompt=system_prompt,
            user_message=user_message,
            config=run_config,
            llm_client=llm_client,
            manifest_path=manifest_path,
        )
        results.append(metadata)

        logger.info(
            "Run %s finished: status=%s, tool_calls=%d",
            run_id,
            metadata.status,
            metadata.tool_call_count,
        )

    # Summary
    statuses = {}
    for r in results:
        statuses[r.status] = statuses.get(r.status, 0) + 1
    logger.info("Batch complete. Status summary: %s", statuses)

    return results


def _execute_single_run(
    run_id: str,
    run_number: int,
    spec: RunSpecification,
    system_prompt: str,
    user_message: str,
    config: ExperimentConfig,
    llm_client: LLMClient,
    manifest_path: Path,
) -> RunMetadata:
    """Execute a single run with retry logic."""
    last_metadata = None

    for attempt in range(1 + config.max_retries):
        run_dir = create_run_directory(
            experiment_root=config.experiment_root,
            task_id=spec.task_id,
            runtime=spec.runtime,
            architecture=spec.architecture,
            condition=spec.condition,
            run_number=run_number if attempt == 0 else run_number + 1000 + attempt,
        )

        tool_log_path = run_dir / "tool_backend.jsonl"
        backend = create_backend(
            backend_type=spec.backend_type,
            workdir=run_dir / "output",
            log_path=tool_log_path,
        )

        start_ns = time.time_ns()

        try:
            record = run_conversation(
                system_prompt=system_prompt,
                user_message=user_message,
                llm_client=llm_client,
                tool_backend=backend,
                config=config,
                run_dir=run_dir,
            )

            end_ns = time.time_ns()

            # Checksum outputs
            checksums = checksum_run_outputs(run_dir, manifest_path)

            metadata = RunMetadata(
                run_id=run_id,
                task_id=spec.task_id,
                runtime=spec.runtime,
                architecture=spec.architecture.value,
                condition=spec.condition.value,
                model_id=spec.model_id or config.llm_model_id,
                temperature=config.temperature,
                max_tool_calls=config.max_tool_calls,
                status=record.status.value,
                tool_call_count=record.tool_call_count,
                declared_completion=record.declared_completion,
                start_timestamp_ns=start_ns,
                end_timestamp_ns=end_ns,
                output_checksum=json.dumps(checksums) if checksums else None,
            )

            # Write metadata
            _write_metadata(run_dir, metadata)

            if record.status != RunStatus.FAILED:
                return metadata

            last_metadata = metadata
            if attempt < config.max_retries:
                logger.warning(
                    "Run %s failed (attempt %d/%d). Retrying.",
                    run_id,
                    attempt + 1,
                    1 + config.max_retries,
                )

        except Exception as e:
            end_ns = time.time_ns()
            logger.error("Run %s crashed: %s", run_id, e)
            last_metadata = RunMetadata(
                run_id=run_id,
                task_id=spec.task_id,
                runtime=spec.runtime,
                architecture=spec.architecture.value,
                condition=spec.condition.value,
                model_id=spec.model_id or config.llm_model_id,
                temperature=config.temperature,
                max_tool_calls=config.max_tool_calls,
                status=RunStatus.FAILED.value,
                tool_call_count=0,
                declared_completion=False,
                start_timestamp_ns=start_ns,
                end_timestamp_ns=end_ns,
                notes=f"Exception: {e}",
            )
            _write_metadata(run_dir, last_metadata)

            if attempt < config.max_retries:
                logger.warning("Retrying after crash (attempt %d).", attempt + 1)

    return last_metadata  # type: ignore[return-value]


def _write_metadata(run_dir: Path, metadata: RunMetadata) -> None:
    """Write run metadata to metadata.json."""
    from dataclasses import asdict

    with open(run_dir / "metadata.json", "w") as f:
        json.dump(asdict(metadata), f, indent=2)
