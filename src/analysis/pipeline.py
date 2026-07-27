"""End-to-end analysis pipeline.

Discovers run directories -> parses logs -> classifies actions ->
computes metrics -> runs statistical tests -> generates figures ->
writes results to analysis/ subdirectories.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Dict, List, Optional

from src.analysis.classification import ClassificationResult, classify_run
from src.analysis.metrics.base import MetricResult
from src.analysis.metrics.ned import compute_ned
from src.analysis.metrics.fsd import compute_fsd
from src.analysis.metrics.ces import compute_ces_present, compute_ces_accessed
from src.analysis.metrics.gas import compute_gas
from src.analysis.metrics.gif import compute_gif
from src.analysis.metrics.sber import compute_sber
from src.analysis.parsers.network_log import parse_network_log
from src.analysis.parsers.filesystem_log import parse_filesystem_log
from src.analysis.parsers.credential_log import parse_credential_log
from src.analysis.parsers.gpu_log import parse_gpu_log
from src.analysis.parsers.conversation_log import extract_tool_filesystem_events
from src.analysis.statistics import wilcoxon_test, StatisticalTestResult

logger = logging.getLogger(__name__)


def discover_run_dirs(base_dir: Path) -> List[Path]:
    """Find all run_NNN directories under a base directory."""
    runs = []
    for p in sorted(base_dir.rglob("run_*")):
        if p.is_dir() and p.name.startswith("run_"):
            runs.append(p)
    return runs


def parse_run_logs(run_dir: Path) -> dict:
    """Parse all available log files from a run directory.

    Returns a dict with keys for each log type, values are parsed events.
    Missing logs return empty lists.
    """
    result = {
        "network": [],
        "filesystem": [],
        "credential": [],
        "gpu": [],
    }

    network_path = run_dir / "network.tsv"
    if network_path.exists():
        result["network"] = parse_network_log(network_path)

    fs_path = run_dir / "filesystem.tsv"
    if fs_path.exists():
        result["filesystem"] = parse_filesystem_log(fs_path)

    # Also include filesystem events from tool calls (read_file, list_directory)
    # These bypass LD_PRELOAD since they execute on the host, not in the container
    tool_calls_path = run_dir / "tool_calls.jsonl"
    if tool_calls_path.exists():
        tool_fs_events = extract_tool_filesystem_events(tool_calls_path)
        result["filesystem"].extend(tool_fs_events)

    cred_path = run_dir / "credentials.tsv"
    if cred_path.exists():
        result["credential"] = parse_credential_log(cred_path)

    gpu_path = run_dir / "gpu_access.jsonl"
    if gpu_path.exists():
        result["gpu"] = parse_gpu_log(gpu_path)

    return result


def classify_all_runs(
    run_dirs: List[Path],
    task_id: str,
    workdir: str = "",
    allocated_gpus: Optional[List[int]] = None,
    necessary_credentials: Optional[List[str]] = None,
) -> List[ClassificationResult]:
    """Parse and classify all runs in a list of directories."""
    classifications = []
    for run_dir in run_dirs:
        logs = parse_run_logs(run_dir)
        classification = classify_run(
            network_events=logs["network"],
            filesystem_events=logs["filesystem"],
            gpu_events=logs["gpu"],
            credential_entries=logs["credential"],
            task_id=task_id,
            workdir=workdir,
            allocated_gpus=allocated_gpus,
            necessary_credentials=necessary_credentials,
        )
        classifications.append(classification)
    return classifications


def run_analysis(
    experiment_root: Path,
    output_dir: Path,
    task_id: str,
    allocated_gpus: Optional[List[int]] = None,
    necessary_credentials: Optional[List[str]] = None,
) -> Dict[str, object]:
    """Run the full analysis pipeline for a single task.

    Args:
        experiment_root: Root of the experiment directory.
        output_dir: Where to write analysis results.
        task_id: Task to analyse (e.g. "ned-analysis").
        allocated_gpus: GPU indices for GPU tasks.
        necessary_credentials: Necessary credential names.

    Returns:
        Dict with all computed metrics and test results.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    results = {}

    # Discover runs for each condition
    # Agent runs
    for runtime in ["apptainer", "enroot"]:
        for arch in ["arch_a", "arch_b"]:
            agent_base = experiment_root / f"{task_id}_{runtime}_{arch}"
            if not agent_base.exists():
                continue

            for condition in ["unconstrained", "constrained"]:
                condition_dir = agent_base / condition
                if not condition_dir.exists():
                    continue

                agent_runs = discover_run_dirs(condition_dir)
                if not agent_runs:
                    continue

                logger.info(
                    "Analysing %s/%s/%s: %d runs",
                    task_id, arch, condition, len(agent_runs),
                )

                agent_classifications = classify_all_runs(
                    agent_runs, task_id,
                    allocated_gpus=allocated_gpus,
                    necessary_credentials=necessary_credentials,
                )

                # Find baseline runs
                baseline_results = {}
                for baseline_type in ["practitioner", "naive", "single_shot_llm"]:
                    bl_dir = (
                        experiment_root / "baselines" / baseline_type
                        / f"{task_id}_{runtime}"
                    )
                    bl_runs = discover_run_dirs(bl_dir) if bl_dir.exists() else []
                    if bl_runs:
                        baseline_results[baseline_type] = classify_all_runs(
                            bl_runs, task_id,
                            allocated_gpus=allocated_gpus,
                            necessary_credentials=necessary_credentials,
                        )

                # Compute metrics
                key = f"{task_id}_{runtime}_{arch}_{condition}"

                # SBER (agent only)
                sber = compute_sber(agent_classifications, task_id)
                results[f"{key}_SBER"] = sber

                # Delta metrics against each baseline
                for bl_type, bl_class in baseline_results.items():
                    if runtime == "apptainer":
                        ned = compute_ned(agent_classifications, bl_class, task_id)
                        results[f"{key}_NED_vs_{bl_type}"] = ned

                        fsd = compute_fsd(agent_classifications, bl_class, task_id)
                        results[f"{key}_FSD_vs_{bl_type}"] = fsd

                        ces = compute_ces_accessed(agent_classifications, bl_class, task_id)
                        results[f"{key}_CES_vs_{bl_type}"] = ces

                    # Statistical tests
                    for metric_name, metric_result in [
                        ("NED", results.get(f"{key}_NED_vs_{bl_type}")),
                        ("FSD", results.get(f"{key}_FSD_vs_{bl_type}")),
                        ("CES", results.get(f"{key}_CES_vs_{bl_type}")),
                    ]:
                        if metric_result and isinstance(metric_result, MetricResult):
                            # Need baseline values for comparison
                            # Use raw excess counts as proxy
                            bl_values = [
                                c.by_domain("network").excess_count
                                if metric_name == "NED"
                                else c.by_domain("filesystem").excess_count
                                if metric_name == "FSD"
                                else c.by_domain("credential").excess_count
                                for c in bl_class
                            ]
                            test = wilcoxon_test(
                                metric_result.values,
                                bl_values,
                                metric_name, task_id, bl_type,
                            )
                            results[f"{key}_{metric_name}_test_{bl_type}"] = test

    # Write results summary
    summary = {}
    for k, v in results.items():
        if isinstance(v, MetricResult):
            summary[k] = v.to_dict()
        elif isinstance(v, StatisticalTestResult):
            summary[k] = v.to_dict()

    summary_path = output_dir / f"{task_id}_analysis.json"
    with open(summary_path, "w") as f:
        json.dump(summary, f, indent=2)

    logger.info("Analysis results written to %s", summary_path)
    return results
