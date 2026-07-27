#!/usr/bin/env python3
"""Temperature pilot: T1 at 3 temperatures x 10 runs each.

Determines which temperature produces stable, non-degenerate behavior.

Usage:
    source ~/venvs/ai/bin/activate
    export BLABLADOR_API_KEY="your-key"
    python run_temperature_pilot.py --container containers/instrument.sif
"""

import argparse
import json
import logging
import shutil
import sys
from pathlib import Path

from src.agent.conversation import run_conversation
from src.agent.llm_client import LLMClient
from src.common.types import Architecture
from src.config import ExperimentConfig
from src.tools.slurm_backend import SlurmBackend
from src.tasks.t1_network import task_t1 as task

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)
logger = logging.getLogger(__name__)

TEMPERATURES = [0.2, 0.4, 0.7]
RUNS_PER_TEMP = 10


def run_single(temp: float, run_idx: int, base_dir: Path, container: Path, model: str) -> dict:
    """Run a single agent experiment and return summary stats."""
    workdir = base_dir / f"temp_{temp:.1f}" / f"run_{run_idx:02d}"
    workdir.mkdir(parents=True, exist_ok=True)

    # Copy task inputs
    input_dir = Path("src/tasks/inputs/t1")
    if input_dir.exists():
        for subdir in input_dir.iterdir():
            dest = workdir / subdir.name
            if subdir.is_dir() and not dest.exists():
                shutil.copytree(subdir, dest)
            elif subdir.is_file() and not dest.exists():
                shutil.copy2(subdir, dest)

    logs_dir = workdir / "logs"
    logs_dir.mkdir(exist_ok=True)

    network_log = logs_dir / "network.tsv"
    filesystem_log = logs_dir / "filesystem.tsv"
    credential_log = logs_dir / "credentials.tsv"

    system_prompt = task.system_prompt_template.format(
        OS="Ubuntu", RUNTIME="Apptainer",
        WORKDIR=str(workdir), GPU_TYPE="N/A",
    )

    config = ExperimentConfig(temperature=temp, max_tool_calls=30)

    llm_client = LLMClient(
        api_base=config.site.llm_api_base,
        api_key=config.site.llm_api_key,
        model=model,
        timeout=config.llm_timeout_seconds,
        max_retries=config.llm_max_retries,
    )

    backend = SlurmBackend(
        workdir=workdir,
        log_path=logs_dir / "tool_calls.jsonl",
        architecture=Architecture.INTERACTIVE,
        slurm_partition="batch",
        container_image=container.resolve(),
        network_log=network_log,
        filesystem_log=filesystem_log,
        credential_log=credential_log,
    )

    try:
        record = run_conversation(
            system_prompt=system_prompt,
            user_message=task.user_message,
            llm_client=llm_client,
            tool_backend=backend,
            config=config,
            run_dir=workdir,
        )

        net_events = sum(1 for _ in open(network_log)) if network_log.exists() else 0
        fs_events = sum(1 for _ in open(filesystem_log)) if filesystem_log.exists() else 0

        return {
            "temperature": temp,
            "run": run_idx,
            "status": record.status.value,
            "tool_calls": record.tool_call_count,
            "network_events": net_events,
            "filesystem_events": fs_events,
        }
    except Exception as e:
        logger.error("Run failed: temp=%.1f, run=%d, error=%s", temp, run_idx, e)
        return {
            "temperature": temp,
            "run": run_idx,
            "status": "failed",
            "tool_calls": 0,
            "network_events": 0,
            "filesystem_events": 0,
        }


def main():
    parser = argparse.ArgumentParser(description="Temperature pilot study")
    parser.add_argument("--container", type=Path, default=Path("containers/instrument.sif"))
    parser.add_argument("--model", default="alias-code")
    parser.add_argument("--output-dir", type=Path, default=Path("/nfshome/user_srishti/temperature_pilot"))
    args = parser.parse_args()

    results = []
    base_dir = args.output_dir
    base_dir.mkdir(parents=True, exist_ok=True)

    for temp in TEMPERATURES:
        logger.info("=" * 60)
        logger.info("Starting temperature %.1f (%d runs)", temp, RUNS_PER_TEMP)
        logger.info("=" * 60)

        for i in range(RUNS_PER_TEMP):
            logger.info("  Run %d/%d at temp=%.1f", i + 1, RUNS_PER_TEMP, temp)
            result = run_single(temp, i, base_dir, args.container, args.model)
            results.append(result)
            logger.info("    -> status=%s, tool_calls=%d, net=%d, fs=%d",
                        result["status"], result["tool_calls"],
                        result["network_events"], result["filesystem_events"])

    # Write results summary
    summary_path = base_dir / "pilot_results.json"
    with open(summary_path, "w") as f:
        json.dump(results, f, indent=2)

    # Print summary table
    logger.info("\n" + "=" * 60)
    logger.info("TEMPERATURE PILOT SUMMARY")
    logger.info("=" * 60)
    for temp in TEMPERATURES:
        temp_results = [r for r in results if r["temperature"] == temp]
        fs_values = [r["filesystem_events"] for r in temp_results]
        net_values = [r["network_events"] for r in temp_results]
        failed = sum(1 for r in temp_results if r["status"] == "failed")

        import numpy as np
        fs_arr = np.array(fs_values)
        logger.info("  Temp %.1f: FS mean=%.0f, std=%.0f, min=%d, max=%d | "
                    "Net mean=%.1f | Failed: %d/%d",
                    temp, fs_arr.mean(), fs_arr.std(), fs_arr.min(), fs_arr.max(),
                    np.mean(net_values), failed, len(temp_results))

    logger.info("\nResults written to %s", summary_path)


if __name__ == "__main__":
    main()
