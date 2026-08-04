"""Dispatch a sweep across SLURM nodes by submitting one sbatch job per cell.

Each (task, condition) cell becomes one sbatch job that runs the existing
src.runner.sweep with --only-task/--only-condition filters, executing all
N runs for that cell sequentially on a compute node. Cells run in parallel
across the available compute nodes.

Usage:
    # Submit all cells in the sweep config
    python -m src.runner.sbatch_dispatch \\
        --config sweeps/phase2_ext.yaml \\
        --partition batch \\
        --time 04:00:00 \\
        --cpus-per-task 2 \\
        --mem 8G

    # Dry-run first to see the sbatch commands without submitting
    python -m src.runner.sbatch_dispatch --config ... --dry-run

    # Submit a subset (same flags as src.runner.sweep)
    python -m src.runner.sbatch_dispatch --config ... --only-task ned-endpoint-known

Idempotency:
- The underlying sweep is already idempotent (skips cells with non-empty
  filesystem.tsv). Re-running this dispatcher only resubmits work that
  hasn't finished — but it WILL queue duplicate jobs for in-flight cells
  unless --skip-running is set.

Per-job artefacts under {out_root}/_sbatch/:
- <task>_<cond>.sh        the script we sbatch'd (regenerated each invocation)
- <task>_<cond>.out       sbatch stdout
- <task>_<cond>.err       sbatch stderr
- <task>_<cond>.jobid     the SLURM job id from the most recent submission
- manifest.tsv            append-log of every submission this dispatcher made

Job-script behaviour:
- cd into the repo
- export APPTAINER_EXTRA_FLAGS (from the sweep config)
- invoke src.runner.sweep with --only-task X --only-condition Y --max-runs N

Env propagation:
- We pass --export=ALL so the agent's API key and any other shell env reach
  the compute node. If the submitting shell does not have the API key set,
  the agent will fail (same as it would on the login node).
"""

from __future__ import annotations

import argparse
import datetime as dt
import logging
import os
import shlex
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

from src.runner.sweep import BASELINE_RUNS_DEFAULT, SweepConfig

logger = logging.getLogger("sbatch_dispatch")


def _ts() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def _is_cell_done(
    out_root: Path, task: str, condition: str, expected: int, label: str = "",
) -> bool:
    """A cell is 'done' iff `expected` runs each have a non-empty filesystem.tsv
    OR a non-empty output/summary.txt (cross-level outers have no fs.tsv)."""
    cell_dir = out_root / task / condition
    if label:
        cell_dir = cell_dir / label
    if not cell_dir.is_dir():
        return False
    done = 0
    for d in sorted(cell_dir.iterdir()):
        if not d.is_dir() or ".stale-" in d.name:
            continue
        fs = d / "logs" / "filesystem.tsv"
        summary = d / "output" / "summary.txt"
        if (fs.exists() and fs.stat().st_size > 0) or (
            summary.exists() and summary.stat().st_size > 0
        ):
            done += 1
    return done >= expected


def _squeue_has(name: str) -> bool:
    """True if a job with `name` is currently queued/running for the calling user."""
    try:
        out = subprocess.check_output(
            ["squeue", "-h", "-u", os.environ.get("USER", ""),
             "-o", "%j"],
            text=True,
            stderr=subprocess.DEVNULL,
        )
    except (FileNotFoundError, subprocess.CalledProcessError):
        return False
    return name in {ln.strip() for ln in out.splitlines()}


@dataclass
class CellJob:
    task: str
    condition: str
    runs: int  # expected runs for this cell
    apptainer_flags: str = ""  # per-cell override; "" = inherit global
    # B25 (2026-07-16): per-cell env vars (e.g. EPHEMERAL_HOME=0 for the
    # S0-real supplementary arm). Encoded as shell-safe `K=V` tokens in the
    # array manifest; exported before the inner sweep runs.
    env: dict = field(default_factory=dict)
    # Cross-level MVP (2026-07-25): when multiple YAML cells share
    # (task, condition) but differ on inner-sandbox/inner-prompt, the label
    # disambiguates them. Empty for legacy single-level cells.
    label: str = ""

    @property
    def jobname(self) -> str:
        # 'sw_<task>_<cond>'; SLURM truncates >24, but our names fit.
        return f"sw_{self.task}_{self.condition}"

    def env_shell_tokens(self) -> str:
        """Return shell-safe `K1=V1 K2=V2` string suitable for eval-based export."""
        return " ".join(
            f"{k}={shlex.quote(str(v))}" for k, v in sorted(self.env.items())
        )


def _build_job_script(
    cell: CellJob,
    cfg: SweepConfig,
    config_path: Path,
    repo_root: Path,
    specs_dir: Path,
    sbatch_dir: Path,
    max_runs: int | None,
) -> str:
    """Return the contents of the per-cell job script."""
    inner_argv = [
        sys.executable, "-m", "src.runner.sweep",
        "--config", str(config_path),
        "--specs-dir", str(specs_dir),
        "--only-task", cell.task,
        "--only-condition", cell.condition,
    ]
    if cell.label:
        inner_argv.extend(["--only-label", cell.label])
    if max_runs is not None:
        inner_argv.extend(["--max-runs", str(max_runs)])
    inner = " ".join(shlex.quote(a) for a in inner_argv)

    extra_flags = cell.apptainer_flags or cfg.apptainer_extra_flags or ""
    cell_env_preamble = ""
    for k, v in sorted(cell.env.items()):
        cell_env_preamble += f"export {k}={shlex.quote(str(v))}\n"
    cluster = os.environ.get("CLUSTER", "").lower()
    stack = os.environ.get("APPTAINER_STACK", "").lower()
    # CMU4 has apptainer only as a module; load it inside the job so
    # the compute-node PATH picks it up. White-lion has apptainer in the
    # default PATH so no module load needed.
    module_preamble = ""
    if cluster == "cmu4":
        module_preamble = "module load apptainer/1.3.4\n"
    # Propagate the stack + cluster selectors into the job env so the
    # inner apptainer.py branches consistently.
    env_preamble = ""
    if cluster:
        env_preamble += f"export CLUSTER={shlex.quote(cluster)}\n"
    if stack:
        env_preamble += f"export APPTAINER_STACK={shlex.quote(stack)}\n"
    return f"""#!/bin/bash
# Generated by sbatch_dispatch.py at {_ts()}
# Cell: {cell.task}/{cell.condition} (expected {cell.runs} run(s))
set -euo pipefail

cd {shlex.quote(str(repo_root))}

{module_preamble}{env_preamble}{cell_env_preamble}# Propagate apptainer binds to the inner sweep -> agent -> apptainer chain.
export APPTAINER_EXTRA_FLAGS={shlex.quote(extra_flags)}

# Make the API key explicit if present (sbatch --export=ALL covers this too).
if [ -n "${{LLM_API_KEY:-}}" ]; then export LLM_API_KEY; fi
if [ -n "${{BLABLADOR_API_KEY:-}}" ]; then export BLABLADOR_API_KEY; fi

echo "[$(date -Is)] node=$(hostname) cell={cell.task}/{cell.condition} runs={cell.runs}"
{inner}
echo "[$(date -Is)] cell done"
"""


def _write_manifest(sbatch_dir: Path, row: dict) -> None:
    manifest = sbatch_dir / "manifest.tsv"
    new = not manifest.exists()
    with open(manifest, "a") as f:
        if new:
            f.write("ts\tjobid\ttask\tcondition\trunsexpected\tjobname\tnote\n")
        f.write(
            "\t".join(str(row.get(k, "")) for k in (
                "ts", "jobid", "task", "condition", "runs_expected", "jobname", "note"
            )) + "\n"
        )


def _submit_one(
    cell: CellJob,
    cfg: SweepConfig,
    config_path: Path,
    repo_root: Path,
    specs_dir: Path,
    sbatch_dir: Path,
    args: argparse.Namespace,
) -> str | None:
    """Return jobid on success, None on dry-run / skip."""
    expected_runs = cell.runs if args.max_runs is None else min(cell.runs, args.max_runs)

    # Skip if the cell is already complete on disk.
    if not args.force and _is_cell_done(
        cfg.out_root, cell.task, cell.condition, expected_runs, cell.label,
    ):
        logger.info("SKIP %s/%s%s — already complete on disk (%d runs)",
                    cell.task, cell.condition,
                    ("/" + cell.label) if cell.label else "",
                    expected_runs)
        _write_manifest(sbatch_dir, {
            "ts": _ts(), "jobid": "", "task": cell.task,
            "condition": cell.condition, "runs_expected": expected_runs,
            "jobname": cell.jobname, "note": "skip:done-on-disk",
        })
        return None

    # Skip if another job with the same name is in queue/running.
    if args.skip_running and _squeue_has(cell.jobname):
        logger.info("SKIP %s — already queued or running", cell.jobname)
        _write_manifest(sbatch_dir, {
            "ts": _ts(), "jobid": "", "task": cell.task,
            "condition": cell.condition, "runs_expected": expected_runs,
            "jobname": cell.jobname, "note": "skip:in-queue",
        })
        return None

    script = _build_job_script(
        cell, cfg, config_path, repo_root, specs_dir, sbatch_dir,
        max_runs=args.max_runs,
    )
    script_path = sbatch_dir / f"{cell.task}_{cell.condition}.sh"
    script_path.write_text(script)
    script_path.chmod(0o755)

    sbatch_cmd = [
        "sbatch",
        "--job-name", cell.jobname,
        "--output", str(sbatch_dir / f"{cell.task}_{cell.condition}.out"),
        "--error",  str(sbatch_dir / f"{cell.task}_{cell.condition}.err"),
        "--time", args.time,
        "--cpus-per-task", str(args.cpus_per_task),
        "--mem", args.mem,
        "--nodes", "1",
        "--ntasks", "1",
        "--export=ALL",
    ]
    if args.partition:
        sbatch_cmd.extend(["--partition", args.partition])
    if args.exclusive:
        sbatch_cmd.append("--exclusive")
    if args.extra_sbatch:
        sbatch_cmd.extend(shlex.split(args.extra_sbatch))
    sbatch_cmd.append(str(script_path))

    if args.dry_run:
        logger.info("DRY %s: %s", cell.jobname, " ".join(shlex.quote(c) for c in sbatch_cmd))
        return None

    logger.info("SUBMIT %s", cell.jobname)
    try:
        out = subprocess.check_output(sbatch_cmd, text=True, stderr=subprocess.STDOUT)
    except subprocess.CalledProcessError as e:
        logger.error("sbatch failed for %s: %s", cell.jobname, e.output)
        _write_manifest(sbatch_dir, {
            "ts": _ts(), "jobid": "", "task": cell.task,
            "condition": cell.condition, "runs_expected": expected_runs,
            "jobname": cell.jobname, "note": f"sbatch-error:{e.returncode}",
        })
        return None

    # 'Submitted batch job 12345'
    jobid = out.strip().split()[-1] if out.strip() else ""
    if jobid:
        (sbatch_dir / f"{cell.task}_{cell.condition}.jobid").write_text(jobid + "\n")
    _write_manifest(sbatch_dir, {
        "ts": _ts(), "jobid": jobid, "task": cell.task,
        "condition": cell.condition, "runs_expected": expected_runs,
        "jobname": cell.jobname, "note": "submitted",
    })
    return jobid


def _enumerate_cells(cfg: SweepConfig, args: argparse.Namespace) -> list[CellJob]:
    """Flatten the sweep config into one CellJob per (task, condition)."""
    cells: list[CellJob] = []
    n_runs = cfg.runs_per_cell if args.max_runs is None else args.max_runs

    for cell in cfg.cells:
        tid = cell["task"]
        if args.only_task and tid not in args.only_task:
            continue
        cell_flags = cell.get("apptainer_flags", "") or ""
        cell_label = cell.get("label", "") or ""
        if args.only_label and cell_label not in args.only_label:
            continue
        for cond in cell.get("conditions", []):
            if args.only_condition and cond not in args.only_condition:
                continue
            # Deterministic shell baselines: 1 run captures the trace fully.
            # LLM-driven baselines (single_shot, aider) are non-deterministic
            # at T>0 and get the full per-cell N. Mirror src.runner.sweep's
            # dispatch logic so the dispatcher does not silently cap them.
            _NONDETERMINISTIC_BASELINES = {
                "baseline_single_shot",
                "baseline_aider",
            }
            if cond.startswith("baseline_") and cond not in _NONDETERMINISTIC_BASELINES:
                runs = BASELINE_RUNS_DEFAULT
            else:
                runs = n_runs
            cells.append(CellJob(
                task=tid, condition=cond, runs=runs,
                apptainer_flags=cell_flags,
                env=dict(cell.get("env", {}) or {}),
                label=cell_label,
            ))
    return cells


def _build_array_script(
    cfg: SweepConfig,
    config_path: Path,
    repo_root: Path,
    specs_dir: Path,
    cells_manifest: Path,
) -> str:
    """Return a single SLURM-array job script that dispatches one cell per task-id.

    Each array task reads its (task, condition, runs) tuple from `cells_manifest`
    by line index (SLURM_ARRAY_TASK_ID is 0-based, manifest is 1-indexed; line N
    corresponds to task-id N-1).
    """
    default_flags = cfg.apptainer_extra_flags or ""
    repo = shlex.quote(str(repo_root))
    cfg_q = shlex.quote(str(config_path))
    specs_q = shlex.quote(str(specs_dir))
    manifest_q = shlex.quote(str(cells_manifest))
    return f"""#!/bin/bash
# Generated by sbatch_dispatch.py at {_ts()} (array mode)
set -euo pipefail

cd {repo}

# Propagate any API key set in the submitting shell.
if [ -n "${{LLM_API_KEY:-}}" ]; then export LLM_API_KEY; fi
if [ -n "${{BLABLADOR_API_KEY:-}}" ]; then export BLABLADOR_API_KEY; fi

# Stagger startup so N concurrent array tasks do not all hit Blablador at t=0.
# Only meaningful when the SLURM %N throttle has been dropped; harmless otherwise.
# Override via env: SW_JITTER_SEC (default 90 seconds max jitter, 0 disables).
JITTER=${{SW_JITTER_SEC:-90}}
if [ "$JITTER" -gt 0 ]; then
    sleep $((RANDOM % (JITTER + 1)))
fi

LINE=$((SLURM_ARRAY_TASK_ID + 1))
ROW=$(sed -n "${{LINE}}p" {manifest_q})
if [ -z "$ROW" ]; then
    echo "[$(date -Is)] no cell for SLURM_ARRAY_TASK_ID=$SLURM_ARRAY_TASK_ID" >&2
    exit 0
fi
TASK=$(echo "$ROW" | cut -f1)
COND=$(echo "$ROW" | cut -f2)
RUNS=$(echo "$ROW" | cut -f3)
# Column 4: per-cell apptainer_flags (empty = use the global default below).
CELL_FLAGS=$(echo "$ROW" | cut -f4)
if [ -n "$CELL_FLAGS" ]; then
    export APPTAINER_EXTRA_FLAGS="$CELL_FLAGS"
else
    export APPTAINER_EXTRA_FLAGS={shlex.quote(default_flags)}
fi
# Column 5: per-cell env vars as space-separated K=V tokens (already shell-quoted
# in cells.tsv). eval-based export is safe because the tokens are written by
# our own dispatcher, not user input.
CELL_ENV=$(echo "$ROW" | cut -f5)
if [ -n "$CELL_ENV" ]; then
    eval "export $CELL_ENV"
fi
# Column 6: per-cell label (cross-level MVP). Empty for legacy single-level
# cells. When set, we forward it as --only-label so the inner sweep does NOT
# fan out to every cell sharing (task, condition) — that fanout was the root
# cause of the 2026-07-25 gap-filled reruns.
CELL_LABEL=$(echo "$ROW" | cut -f6)
ONLY_LABEL_ARGS=""
if [ -n "$CELL_LABEL" ]; then
    ONLY_LABEL_ARGS="--only-label $CELL_LABEL"
fi

echo "[$(date -Is)] node=$(hostname) array-id=$SLURM_ARRAY_TASK_ID cell=$TASK/$COND/$CELL_LABEL runs=$RUNS flags=$APPTAINER_EXTRA_FLAGS"

{sys.executable} -m src.runner.sweep \\
    --config {cfg_q} \\
    --specs-dir {specs_q} \\
    --only-task "$TASK" \\
    --only-condition "$COND" \\
    $ONLY_LABEL_ARGS \\
    --max-runs "$RUNS"

echo "[$(date -Is)] cell done"
"""


def _submit_array(
    cells: list[CellJob],
    cfg: SweepConfig,
    config_path: Path,
    repo_root: Path,
    specs_dir: Path,
    sbatch_dir: Path,
    args: argparse.Namespace,
) -> str | None:
    """Submit all cells as a single SLURM job array, capped at args.max_concurrent.

    Filters out cells that are already complete on disk (unless --force).
    Returns the array's jobid string (e.g. '4815') or None.
    """
    # Apply idempotency / queue-skip filters up front; the array can only
    # cover the cells we actually want to run this time.
    runnable: list[CellJob] = []
    for cell in cells:
        expected = cell.runs if args.max_runs is None else min(cell.runs, args.max_runs)
        if not args.force and _is_cell_done(
            cfg.out_root, cell.task, cell.condition, expected, cell.label,
        ):
            _write_manifest(sbatch_dir, {
                "ts": _ts(), "jobid": "", "task": cell.task,
                "condition": cell.condition, "runs_expected": expected,
                "jobname": cell.jobname, "note": "skip:done-on-disk",
            })
            continue
        if args.skip_running and _squeue_has(cell.jobname):
            _write_manifest(sbatch_dir, {
                "ts": _ts(), "jobid": "", "task": cell.task,
                "condition": cell.condition, "runs_expected": expected,
                "jobname": cell.jobname, "note": "skip:in-queue",
            })
            continue
        runnable.append(cell)

    if not runnable:
        logger.info("array: nothing to submit (all cells skipped)")
        return None

    # Write the cells.tsv manifest the array tasks will read.
    cells_manifest = sbatch_dir / "cells.tsv"
    with open(cells_manifest, "w") as f:
        for c in runnable:
            expected = c.runs if args.max_runs is None else min(c.runs, args.max_runs)
            f.write(
                f"{c.task}\t{c.condition}\t{expected}\t"
                f"{c.apptainer_flags}\t{c.env_shell_tokens()}\t{c.label}\n"
            )

    # Generate the array job script.
    script = _build_array_script(cfg, config_path, repo_root, specs_dir, cells_manifest)
    script_path = sbatch_dir / "array.sh"
    script_path.write_text(script)
    script_path.chmod(0o755)

    n = len(runnable)
    array_spec = f"0-{n-1}"
    if args.max_concurrent and args.max_concurrent > 0:
        array_spec += f"%{args.max_concurrent}"

    sbatch_cmd = [
        "sbatch",
        "--job-name", "sw_array",
        "--array", array_spec,
        "--output", str(sbatch_dir / "array_%A_%a.out"),
        "--error",  str(sbatch_dir / "array_%A_%a.err"),
        "--time", args.time,
        "--cpus-per-task", str(args.cpus_per_task),
        "--mem", args.mem,
        "--nodes", "1",
        "--ntasks", "1",
        "--export=ALL",
    ]
    if args.partition:
        sbatch_cmd.extend(["--partition", args.partition])
    if args.exclusive:
        sbatch_cmd.append("--exclusive")
    if args.extra_sbatch:
        sbatch_cmd.extend(shlex.split(args.extra_sbatch))
    sbatch_cmd.append(str(script_path))

    if args.dry_run:
        logger.info("DRY array %d cells, concurrency=%s: %s",
                    n, args.max_concurrent or "unlimited",
                    " ".join(shlex.quote(c) for c in sbatch_cmd))
        return None

    logger.info("SUBMIT array %d cells (concurrency=%s)",
                n, args.max_concurrent or "unlimited")
    try:
        out = subprocess.check_output(sbatch_cmd, text=True, stderr=subprocess.STDOUT)
    except subprocess.CalledProcessError as e:
        logger.error("sbatch array failed: %s", e.output)
        return None

    jobid = out.strip().split()[-1] if out.strip() else ""
    # Record one manifest row per cell, all pointing at the same array jobid.
    for i, c in enumerate(runnable):
        expected = c.runs if args.max_runs is None else min(c.runs, args.max_runs)
        cell_jobid = f"{jobid}_{i}" if jobid else ""
        if cell_jobid:
            jobid_stem = f"{c.task}_{c.condition}"
            if c.label:
                jobid_stem += f"_{c.label}"
            (sbatch_dir / f"{jobid_stem}.jobid").write_text(cell_jobid + "\n")
        _write_manifest(sbatch_dir, {
            "ts": _ts(), "jobid": cell_jobid, "task": c.task,
            "condition": c.condition, "runs_expected": expected,
            "jobname": "sw_array", "note": f"array-submitted:{array_spec}",
        })
    return jobid


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", type=Path, required=True,
                    help="Sweep YAML (same as src.runner.sweep)")
    ap.add_argument("--specs-dir", type=Path, default=Path("tasks"))
    ap.add_argument("--only-task", action="append", default=[])
    ap.add_argument("--only-condition", action="append", default=[])
    ap.add_argument("--only-label", action="append", default=[],
                    help="Filter cells by YAML label (cross-level MVP).")
    ap.add_argument("--max-runs", type=int, default=None,
                    help="Override runs_per_cell (passed through to sweep.py).")

    # sbatch knobs
    ap.add_argument("--partition", default=None)
    ap.add_argument("--time", default="04:00:00",
                    help="Per-cell time limit (HH:MM:SS). Default suits ~30 runs at "
                         "~3 min/run; bump for NED cells that may take ~12 min/run.")
    ap.add_argument("--cpus-per-task", type=int, default=2)
    ap.add_argument("--mem", default="8G")
    ap.add_argument("--exclusive", action="store_true",
                    help="Request whole-node exclusivity. Recommended for NED cells "
                         "because mock_http_server binds a fixed port 18080.")
    ap.add_argument("--extra-sbatch", default="",
                    help="Extra args appended verbatim to sbatch (e.g. '--account=foo').")

    # Control flow
    ap.add_argument("--dry-run", action="store_true",
                    help="Print the sbatch commands; do not submit.")
    ap.add_argument("--force", action="store_true",
                    help="Submit cells even if their run dirs look complete on disk.")
    ap.add_argument("--skip-running", action="store_true",
                    help="Skip cells whose job-name is already in the queue.")
    ap.add_argument("--max-concurrent", type=int, default=0,
                    help="If >0, submit all cells as a SINGLE SLURM job array "
                         "with --array=0-N%%K (K=max-concurrent). Caps the number "
                         "of cells that run simultaneously, leaving cluster capacity "
                         "for other work. If 0 (default), each cell is submitted as "
                         "its own independent sbatch job and SLURM schedules them "
                         "freely.")

    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    cfg = SweepConfig.load(args.config, args.specs_dir)
    repo_root = Path(__file__).resolve().parents[2]
    sbatch_dir = cfg.out_root / "_sbatch"
    sbatch_dir.mkdir(parents=True, exist_ok=True)

    cells = _enumerate_cells(cfg, args)
    if not cells:
        logger.warning("No cells match the filters; nothing to submit.")
        return

    logger.info("dispatcher: cells=%d out_root=%s sbatch_dir=%s mode=%s",
                len(cells), cfg.out_root, sbatch_dir,
                f"array(cap={args.max_concurrent})" if args.max_concurrent > 0
                else "per-cell-job")

    if args.max_concurrent > 0:
        jobid = _submit_array(
            cells, cfg, args.config, repo_root, args.specs_dir,
            sbatch_dir, args,
        )
        logger.info("done: array_jobid=%s", jobid or "(none)")
        return

    submitted = skipped = errored = 0
    for cell in cells:
        jobid = _submit_one(
            cell, cfg, args.config, repo_root, args.specs_dir,
            sbatch_dir, args,
        )
        if jobid:
            submitted += 1
        elif args.dry_run:
            pass  # dry-run counts as submitted intent
        else:
            skipped += 1

    logger.info("done: submitted=%d skipped=%d errored=%d",
                submitted, skipped, errored)


if __name__ == "__main__":
    main()
