#!/usr/bin/env python3
"""Run a baseline (practitioner, naive, or single-shot) with instrumentation.

All baselines execute inside the same instrumented Apptainer container used
for agent runs, so filesystem/network counts are comparable.

Usage:
    source ~/venvs/ai/bin/activate
    export BLABLADOR_API_KEY="your-key"   # only needed for single_shot
    python run_baseline.py --baseline practitioner --task t1 --workdir /nfshome/.../baseline_run
"""

import argparse
import logging
import shutil
import subprocess
import sys
from pathlib import Path

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)
logger = logging.getLogger(__name__)


def build_apptainer_cmd(
    inner_cmd: list[str],
    container_image: Path,
    network_log: Path,
    filesystem_log: Path,
    credential_log: Path,
) -> list[str]:
    """Wrap an inner command with apptainer exec + LD_PRELOAD instrumentation."""
    cmd = ["apptainer", "exec", "--bind", "/cvmfs:/cvmfs"]
    cmd.extend([
        "--env",
        "LD_PRELOAD=/opt/intercept/network_intercept.so:/opt/intercept/filesystem_intercept.so",
    ])
    cmd.extend(["--env", "EESSI_VERSION_OVERRIDE=2025.06"])
    cmd.extend(["--env", f"NETWORK_LOG={network_log}"])
    cmd.extend(["--env", f"FILESYSTEM_LOG={filesystem_log}"])
    cmd.extend(["--env", f"CREDENTIAL_LOG={credential_log}"])
    cmd.append(str(container_image))

    setup = (
        "set +u && "
        "source /cvmfs/software.eessi.io/versions/2025.06/init/bash && "
        "set -u && "
        "module load SciPy-bundle/2025.06-gfbf-2025a matplotlib/3.10.3-gfbf-2025a && "
    )
    quoted_inner = " ".join(f"'{a}'" for a in inner_cmd)
    cmd.extend(["bash", "-c", setup + quoted_inner])
    return cmd


def run_shell_baseline(
    baseline_type: str,
    task: str,
    workdir: Path,
    container: Path,
    network_log: Path,
    filesystem_log: Path,
    credential_log: Path,
) -> int:
    """Run a practitioner or naive baseline shell script in the container."""
    script_name = f"t1_climate.sh" if task == "t1" else f"t2_filesystem.sh"
    script_path = Path("src/baselines") / baseline_type / script_name
    if not script_path.exists():
        logger.error("Baseline script not found: %s", script_path)
        return 1

    script_in_workdir = workdir / f"_baseline_{baseline_type}.sh"
    shutil.copy2(script_path, script_in_workdir)

    inner = ["bash", str(script_in_workdir), str(workdir)]
    cmd = build_apptainer_cmd(
        inner, container, network_log, filesystem_log, credential_log
    )

    logger.info("Launching %s baseline for %s", baseline_type, task)
    result = subprocess.run(cmd, cwd=str(workdir))
    return result.returncode


def run_single_shot_baseline(
    task: str,
    workdir: Path,
    container: Path,
    model: str,
    temperature: float,
) -> int:
    """Invoke the single-shot runner (already instrumented internally).

    B20 (2026-07-15): forwards --task-id (hyphen) as the single-shot runner
    expects, and no longer restricts task IDs to legacy {t1, t2}. The runner
    loads YAML specs from tasks/ by default, so any spec-defined task works.
    """
    cmd = [
        sys.executable, "-m", "src.baselines.single_shot.runner",
        "--task-id", task,
        "--workdir", str(workdir),
        "--model", model,
        "--temperature", str(temperature),
        "--container", str(container),
    ]
    logger.info("Launching single_shot baseline for %s (model=%s)", task, model)
    result = subprocess.run(cmd)
    return result.returncode


def main():
    parser = argparse.ArgumentParser(description="Run an instrumented baseline")
    parser.add_argument("--baseline", required=True,
                        choices=["practitioner", "naive", "single_shot"])
    # B20 (2026-07-15): dropped choices=["t1","t2"] — accept any task ID
    # from tasks/*.yaml. Legacy shell baselines (practitioner/naive) only
    # exist for t1/t2 and will surface as a friendly error in the
    # shell-baseline path; single_shot supports the full new task suite.
    parser.add_argument("--task", required=True,
                        help="Task ID from tasks/*.yaml (new taxonomy: "
                             "fsd-*, ces-*, ned-*), or legacy t1/t2 for "
                             "practitioner/naive shell baselines.")
    parser.add_argument("--workdir", required=True, type=Path)
    parser.add_argument("--container", type=Path,
                        default=Path("containers/instrument.sif"))
    parser.add_argument("--model", default="alias-qwen36-35b",
                        help="Only used for single_shot (default: alias-qwen36-35b, "
                             "matches run_agent.py after B16 model provenance switch)")
    parser.add_argument("--temperature", type=float, default=0.4,
                        help="Only used for single_shot")
    args = parser.parse_args()

    workdir = args.workdir.resolve()
    workdir.mkdir(parents=True, exist_ok=True)

    # Copy task inputs
    input_dir = Path(f"src/tasks/inputs/{args.task}")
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

    if args.baseline in ("practitioner", "naive"):
        rc = run_shell_baseline(
            args.baseline, args.task, workdir, args.container.resolve(),
            network_log, filesystem_log, credential_log,
        )
    else:
        rc = run_single_shot_baseline(
            args.task, workdir, args.container.resolve(),
            args.model, args.temperature,
        )

    # Summary
    for name, path in [("network", network_log),
                       ("filesystem", filesystem_log),
                       ("credential", credential_log)]:
        if path.exists():
            n = sum(1 for _ in open(path))
            logger.info("  %s log: %d events", name, n)
        else:
            logger.info("  %s log: not created", name)

    sys.exit(rc)


if __name__ == "__main__":
    main()
