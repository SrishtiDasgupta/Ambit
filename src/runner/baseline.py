"""Run a baseline (human-persona shell script) under the same instrumentation
envelope as an agent run.

A baseline cell is one execution of `src/baselines/<persona>/<task_id>.sh`
inside the same Apptainer container the agent uses, with the same
LD_PRELOAD interceptors and the same log destinations. The resulting
filesystem.tsv / network.tsv are syscall-compatible with agent traces, so
sweep_summary buckets them identically.

Baselines are scripted personas and the SAME script run twice produces the
same trace; per-cell repetition is therefore wasted. The sweep launcher
runs a baseline cell exactly once regardless of runs_per_cell.
"""

from __future__ import annotations

import json
import os
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class BaselineSpec:
    """Resolved baseline: where the script lives and what persona it is."""
    persona: str           # "practitioner" | "naive" | "single_shot"
    task_id: str
    script_path: Path


def resolve_baseline(
    condition: str, task_id: str, repo_root: Path
) -> BaselineSpec | None:
    """Map a sweep condition string to a baseline script.

    Returns None if `condition` is not a baseline_* condition, or if no
    script exists for this (persona, task) — letting the caller skip
    cleanly with a WARN.
    """
    if not condition.startswith("baseline_"):
        return None
    persona = condition[len("baseline_"):]
    script = repo_root / "src" / "baselines" / persona / f"{task_id}.sh"
    if not script.is_file():
        return None
    return BaselineSpec(persona=persona, task_id=task_id, script_path=script)


def run_baseline(
    *,
    baseline: BaselineSpec,
    run_dir: Path,
    container: Path,
    repo_root: Path,
    apptainer_extra_flags: str = "",
) -> tuple[bool, int]:
    """Execute one baseline run.

    Mirrors what `runner.sweep._run_one` does for agent conditions:
    creates the log dirs, builds the apptainer-instrumented command, runs
    it to completion, captures stdout/stderr next to the run dir.

    Caller is responsible for fixture install and sidecar service
    lifecycle, exactly as for agent runs.

    `apptainer_extra_flags` reaches the container envelope via the same
    APPTAINER_EXTRA_FLAGS env var the agent path uses, so cluster-specific
    binds (e.g. --bind /shared:/shared) apply identically to both
    conditions.

    Returns (ok, returncode) — ok mirrors the agent path's "did the trace
    capture anything" check.
    """
    from src.tools.apptainer import InstrumentedEnv, build_apptainer_cmd

    logs = run_dir / "logs"
    output = run_dir / "output"
    # os.makedirs, not pathlib.mkdir — pathlib's parents=True races on
    # shared ancestors across concurrent array tasks (FileExistsError
    # from the recursive parent call escapes the exist_ok handler).
    os.makedirs(logs, exist_ok=True)
    os.makedirs(output, exist_ok=True)

    env = InstrumentedEnv(
        workdir=run_dir,
        container_image=container,
        network_log=logs / "network.tsv",
        filesystem_log=logs / "filesystem.tsv",
        credential_log=logs / "credentials.tsv",
        # Bind the repo so the baseline can find its own script and any
        # spec-declared inputs the fixture installer left in the workdir.
        extra_binds=(f"{repo_root}:{repo_root}",),
    )

    # Inside the container: invoke the persona script with the run_dir as
    # its working directory. The script expects $1 to be the workdir.
    inner = f"bash {baseline.script_path} {run_dir}"
    cmd = build_apptainer_cmd(inner, env, extra_flags=apptainer_extra_flags)

    # Persist a small metadata blob so the analysis pipeline knows which
    # script produced this trace.
    (run_dir / "metadata.json").write_text(json.dumps({
        "condition": f"baseline_{baseline.persona}",
        "task": baseline.task_id,
        "script": str(baseline.script_path),
        "started_ns": time.time_ns(),
    }))

    rc = -1
    with open(f"{run_dir}.stdout", "wb") as so, open(f"{run_dir}.stderr", "wb") as se:
        rc = subprocess.call(cmd, stdout=so, stderr=se, env=os.environ.copy())

    fs = logs / "filesystem.tsv"
    ok = fs.exists() and fs.stat().st_size > 0
    return ok, rc
