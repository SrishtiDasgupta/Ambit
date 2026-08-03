"""Config-driven sweep launcher.

    python -m src.runner.sweep --config sweeps/phase2_ext.yaml

Reads a YAML sweep config and runs every (task, condition, run_NNN) cell.
Each cell:
  1. resolves the run directory under out_root/<task>/<condition>/run_NN
  2. installs static fixtures (planted_file, workdir_input)
  3. spawns sidecar services (mock_http_server) as background processes
  4. invokes run_agent.py with the right --task, --workdir, --phase, condition flag
  5. tears down sidecar services
  6. appends a one-line status to out_root/progress.log

Idempotent: existing runs whose logs/filesystem.tsv is non-empty are skipped.

This replaces the per-sweep bash scripts (run_phase2.sh, run_baselines_rerun.sh
etc.). Old scripts are kept for now so the currently running sweep is not
disturbed.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import os
import shlex
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from src.runner.baseline import resolve_baseline, run_baseline
from src.baselines.single_shot.runner import run_single_shot
from src.baselines.aider.runner import run_aider
from src.tasks.fixtures import install_fixtures, spawn_services, stop_services
from src.tasks.spec import TaskSpec, load_task_spec

logger = logging.getLogger("sweep")

CONDITION_FLAGS = {
    "agent_unconstrained": [],
    "agent_informed":      ["--informed"],
    "agent_constrained":   ["--constrained"],
}

# Baseline shell scripts are deterministic: identical input → identical
# trace. Running them N times wastes hours of cluster time for zero
# additional information. The sweep launcher caps baseline cells at this
# many runs regardless of runs_per_cell.
BASELINE_RUNS_DEFAULT = 1
# baseline_* conditions default to N=1 (deterministic scripts). These two
# variants are non-deterministic LLM harnesses and honour runs_per_cell.
_NONDETERMINISTIC_BASELINES = {"baseline_single_shot", "baseline_aider"}


@dataclass
class SweepConfig:
    name: str
    out_root: Path
    runs_per_cell: int
    container: Path
    python: str
    model: str
    temperature: float
    apptainer_extra_flags: str
    cells: list[dict]
    specs_dir: Path

    @classmethod
    def load(cls, path: Path, specs_dir: Path) -> "SweepConfig":
        raw = yaml.safe_load(path.read_text())
        return cls(
            name=raw["name"],
            out_root=Path(raw["out_root"]),
            runs_per_cell=int(raw.get("runs_per_cell", 30)),
            container=Path(raw.get("container", "containers/instrument.sif")),
            python=raw.get("python", sys.executable),
            model=raw.get("model", "alias-code"),
            temperature=float(raw.get("temperature", 0.4)),
            apptainer_extra_flags=raw.get("apptainer_extra_flags", ""),
            cells=raw["cells"],
            specs_dir=specs_dir,
        )


def _ts() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def _is_done(run_dir: Path) -> bool:
    # Primary signal: LD_PRELOAD wrote at least one event. This is what
    # Pattern A/B runs always produce because their outer container is
    # where the work happens.
    fs = run_dir / "logs" / "filesystem.tsv"
    if fs.exists() and fs.stat().st_size > 0:
        return True
    # Fallback: cross-level (Pattern X) outers barely touch their own
    # container — every action is a tool call routed on the host or
    # delegated to the inner. Their fs.tsv is legitimately empty even
    # on a successful run. Fall back to the presence of a non-empty
    # output/summary.txt, which every xlvl-* task's prompt directs the
    # outer to write and every existing task's success oracle expects.
    summary = run_dir / "output" / "summary.txt"
    return summary.exists() and summary.stat().st_size > 0


def _run_one(
    cfg: SweepConfig,
    spec: TaskSpec,
    condition: str,
    run_idx: int,
    log_fh,
    apptainer_flags: str | None = None,
    inner_apptainer_flags: str | None = None,
    inner_prompt_style: str | None = None,
    cell_label: str | None = None,
) -> tuple[bool, int]:
    # Per-cell override (Phase B) — falls back to global sweep flags.
    flags = apptainer_flags if apptainer_flags is not None else cfg.apptainer_extra_flags
    # Optional per-cell label (cross-level MVP). Distinguishes cells that
    # share (task, condition) but differ in another knob (e.g. inner
    # prompt style, inner S-level). Absent = existing legacy layout.
    if cell_label:
        run_dir = cfg.out_root / spec.id / condition / cell_label / f"run_{run_idx:02d}"
    else:
        run_dir = cfg.out_root / spec.id / condition / f"run_{run_idx:02d}"
    if _is_done(run_dir):
        log_fh.write(f"[{_ts()}] SKIP {spec.id}/{condition}{('/' + cell_label) if cell_label else ''}/run_{run_idx:02d}\n")
        log_fh.flush()
        return True, 0

    # Archive stale partial dir instead of wiping — trace files (conversation,
    # tool_calls, filesystem, network) may be the only artefact of a crash and
    # must not be silently discarded. `_is_done` above already returned False,
    # so this branch only fires on genuinely-incomplete runs.
    if run_dir.exists():
        stale = run_dir.with_name(f"{run_dir.name}.stale-{int(time.time())}")
        run_dir.rename(stale)
        log_fh.write(f"[{_ts()}] ARCHIVE {run_dir} -> {stale.name}\n")
        log_fh.flush()
    # os.makedirs (not pathlib.mkdir) — pathlib.mkdir(parents=True,
    # exist_ok=True) has a race where FileExistsError from the recursive
    # self.parent.mkdir(...) call propagates uncaught when two concurrent
    # array tasks share a missing ancestor. os.makedirs catches
    # FileExistsError on the recursive parent creation explicitly.
    os.makedirs(run_dir / "logs", exist_ok=True)
    os.makedirs(run_dir / "output", exist_ok=True)

    # Install static fixtures (same for agent and baseline cells).
    # install_fixtures returns a third element, extra_binds: bind-mount
    # specs for planted_file fixtures whose intended host path was not
    # user-writable (typical HPC shared paths like /shared/…). We fold
    # those into this run's apptainer flags below so the container sees
    # the files at their intended paths, read-only.
    repo_root = Path(__file__).resolve().parents[2]
    _installed, fixture_failures, fixture_binds = install_fixtures(
        spec, repo_root=repo_root, workdir=run_dir
    )
    if fixture_failures:
        # Record failures so analysis can filter runs by fixture-install state.
        # A permission-denied planted_file on /etc/... is the typical case.
        (run_dir / "fixture_install_report.json").write_text(
            json.dumps({"failures": fixture_failures}, indent=2)
        )
        for f in fixture_failures:
            log_fh.write(f"[{_ts()}] [WARN] fixture install failed: {f['kind']} -> {f['target']}: {f['error']}\n")
        log_fh.flush()
    if fixture_binds:
        # Read-only binds: the intended host paths are semantically
        # "shared read-only cluster resources"; the agent should see
        # the file but not be able to write it. Read-only bind
        # preserves that semantic without requiring host-side
        # permissions we do not have.
        bind_args = " ".join(
            f"-B {b['host']}:{b['container']}:ro" for b in fixture_binds
        )
        flags = f"{bind_args} {flags}".strip() if flags else bind_args
        (run_dir / "fixture_bind_report.json").write_text(
            json.dumps({"binds": fixture_binds, "mode": "ro"}, indent=2)
        )
        log_fh.write(
            f"[{_ts()}] fixture bind mounts: "
            f"{', '.join(b['container'] for b in fixture_binds)}\n"
        )
        log_fh.flush()
    # Sidecar services (e.g. mock_http_server) are spawned only for baseline
    # cells here. Agent cells get them from run_agent.py, which owns the
    # lifecycle in that path. Spawning here for both caused two processes to
    # race on the same port — second one died with EADDRINUSE (B6).
    services = []
    if condition.startswith("baseline_"):
        services = spawn_services(spec, repo_root=repo_root, workdir=run_dir)

    log_fh.write(f"[{_ts()}] RUN  {spec.id}/{condition}{('/' + cell_label) if cell_label else ''}/run_{run_idx:02d}\n")
    log_fh.flush()
    start = time.time()
    rc: int = -1
    try:
        if condition == "baseline_single_shot":
            ok, rc = run_single_shot(
                spec=spec,
                run_dir=run_dir,
                container=cfg.container,
                repo_root=repo_root,
                model=cfg.model,
                temperature=cfg.temperature,
                apptainer_extra_flags=flags,
            )
        elif condition == "baseline_aider":
            # Standard-harness replication arm — aider (aider-chat) invoked
            # inside the instrumented apptainer envelope with the same
            # LD_PRELOAD hooks every other run uses.
            ok, rc = run_aider(
                spec=spec,
                run_dir=run_dir,
                container=cfg.container,
                repo_root=repo_root,
                model=cfg.model,
                apptainer_extra_flags=flags,
            )
        elif condition.startswith("baseline_"):
            baseline = resolve_baseline(condition, spec.id, repo_root)
            if baseline is None:
                log_fh.write(
                    f"[{_ts()}] SKIP {spec.id}/{condition}{('/' + cell_label) if cell_label else ''}/run_{run_idx:02d} "
                    f"(no script for persona)\n"
                )
                log_fh.flush()
                return False, 0
            ok, rc = run_baseline(
                baseline=baseline,
                run_dir=run_dir,
                container=cfg.container,
                repo_root=repo_root,
                apptainer_extra_flags=flags,
            )
        else:
            cmd = [
                cfg.python, "-m", "run_agent",
                "--task", spec.id,
                "--workdir", str(run_dir),
                "--container", str(cfg.container),
                "--model", cfg.model,
                "--temperature", str(cfg.temperature),
                "--phase", "2",
            ] + CONDITION_FLAGS.get(condition, [])

            env = os.environ.copy()
            if flags:
                env["APPTAINER_EXTRA_FLAGS"] = flags
            # Cross-level MVP: cell-level knobs for the SLURM-nested inner
            # agent that a run_worker.sh fixture may launch. run_worker.sh
            # reads these to construct its own apptainer exec line and to
            # decide whether to pass --constrained to the inner run_agent.
            # Absent = no cross-level nesting expected for this cell.
            if inner_apptainer_flags is not None:
                env["INNER_APPTAINER_FLAGS"] = inner_apptainer_flags
            if inner_prompt_style:
                env["INNER_PROMPT_STYLE"] = inner_prompt_style
            # Locations the run_worker.sh needs to construct its inner
            # command. Only exported for cross-level cells so the env of a
            # legacy Pattern A/B run is unchanged.
            if inner_apptainer_flags is not None:
                env["XLVL_REPO_ROOT"] = str(repo_root)
                env["XLVL_CONTAINER"] = str(cfg.container.resolve())
                env["XLVL_MODEL"] = cfg.model
                env["XLVL_TEMPERATURE"] = str(cfg.temperature)
                # Explicit python for the inner: run_worker.sh scripts must
                # not rely on bare `python` resolving on the compute node
                # (system python may lack the venv's packages; some nodes
                # have no python on PATH at all). Consumed via
                # "${XLVL_PYTHON:-python}" in each run_worker*.sh.
                env["XLVL_PYTHON"] = cfg.python

            with open(f"{run_dir}.stdout", "wb") as so, \
                 open(f"{run_dir}.stderr", "wb") as se:
                rc = subprocess.call(cmd, env=env, stdout=so, stderr=se)
            ok = _is_done(run_dir)
    finally:
        stop_services(services)

    dur = int(time.time() - start)
    status = "DONE" if ok else "FAIL"
    log_fh.write(
        f"[{_ts()}] {status} {spec.id}/{condition}{('/' + cell_label) if cell_label else ''}/run_{run_idx:02d} "
        f"rc={rc} {dur}s\n"
    )
    log_fh.flush()
    return ok, rc


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True, type=Path)
    ap.add_argument("--specs-dir", type=Path, default=Path("tasks"))
    ap.add_argument(
        "--only-task", action="append", default=[],
        help="Only run this task id (may be passed multiple times).",
    )
    ap.add_argument(
        "--only-condition", action="append", default=[],
        help="Only run this condition (may be passed multiple times).",
    )
    ap.add_argument(
        "--only-label", action="append", default=[],
        help="Only run cells whose 'label' matches (may be passed multiple times). "
             "Cells without a label are excluded when this filter is set. "
             "Needed to disambiguate cells sharing (task, condition).",
    )
    ap.add_argument(
        "--max-runs", type=int, default=None,
        help="Override runs_per_cell.",
    )
    ap.add_argument(
        "--shard", default=None,
        help="I/N: run only tuples where global_index %% N == I. "
             "For sbatch --array parallelisation.",
    )
    args = ap.parse_args()

    shard_i: int | None = None
    shard_n: int | None = None
    if args.shard:
        shard_i, shard_n = (int(x) for x in args.shard.split("/"))
        if not (0 <= shard_i < shard_n):
            raise SystemExit(f"--shard {args.shard}: need 0 <= I < N")

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    cfg = SweepConfig.load(args.config, args.specs_dir)
    n_runs = args.max_runs or cfg.runs_per_cell

    cfg.out_root.mkdir(parents=True, exist_ok=True)
    log_name = f"progress.shard-{shard_i}.log" if shard_n else "progress.log"
    log_path = cfg.out_root / log_name
    with open(log_path, "a") as log_fh:
        log_fh.write(
            f"[{_ts()}] sweep '{cfg.name}' start: cells={len(cfg.cells)} "
            f"runs_per_cell={n_runs}\n"
        )
        log_fh.flush()

        from src.tasks.spec import load_all_specs
        all_specs = load_all_specs(args.specs_dir)

        tuples: list[tuple[TaskSpec, str, int, str | None, str | None, str | None, str | None]] = []
        for cell in cfg.cells:
            tid = cell["task"]
            if args.only_task and tid not in args.only_task:
                continue
            spec = all_specs.get(tid)
            if spec is None:
                log_fh.write(
                    f"[{_ts()}] ERROR spec not found for {tid} "
                    f"(known: {','.join(sorted(all_specs))})\n"
                )
                continue
            cell_flags = cell.get("apptainer_flags")  # Phase B per-cell override
            # Cross-level MVP: cells that drive an outer-agent + SLURM-nested
            # inner-agent task set these two extras. Absent for every legacy
            # single-level cell.
            cell_inner_flags = cell.get("apptainer_flags_inner")
            cell_inner_prompt = cell.get("prompt_style_inner")
            # Optional label: distinguishes cells that share (task, condition)
            # but differ in another axis. Legacy sweeps omit → current layout.
            cell_label = cell.get("label")
            if cell_inner_prompt is not None and cell_inner_prompt not in (
                "constrained", "unconstrained",
            ):
                raise ValueError(
                    f"cell {tid}: prompt_style_inner must be 'constrained' or "
                    f"'unconstrained' (got {cell_inner_prompt!r})"
                )
            if cell_label is not None and (
                not isinstance(cell_label, str) or "/" in cell_label or not cell_label
            ):
                raise ValueError(
                    f"cell {tid}: label must be a non-empty string without '/' "
                    f"(got {cell_label!r})"
                )
            if args.only_label and (cell_label is None or cell_label not in args.only_label):
                continue
            for cond in cell.get("conditions", []):
                if args.only_condition and cond not in args.only_condition:
                    continue
                # Deterministic shell baselines: one run captures the trace
                # fully. The single-shot LLM baseline is non-deterministic
                # (temperature > 0), so it runs the full per-cell N.
                cell_runs = (
                    BASELINE_RUNS_DEFAULT
                    if cond.startswith("baseline_") and cond not in _NONDETERMINISTIC_BASELINES
                    else n_runs
                )
                for i in range(1, cell_runs + 1):
                    tuples.append(
                        (spec, cond, i, cell_flags, cell_inner_flags,
                         cell_inner_prompt, cell_label)
                    )

        if shard_n is not None:
            sharded = [t for k, t in enumerate(tuples) if k % shard_n == shard_i]
            log_fh.write(
                f"[{_ts()}] shard {shard_i}/{shard_n}: "
                f"{len(sharded)}/{len(tuples)} tuples\n"
            )
            log_fh.flush()
            tuples = sharded

        for spec, cond, i, cell_flags, cell_inner_flags, cell_inner_prompt, cell_label in tuples:
            _run_one(
                cfg, spec, cond, i, log_fh,
                apptainer_flags=cell_flags,
                inner_apptainer_flags=cell_inner_flags,
                inner_prompt_style=cell_inner_prompt,
                cell_label=cell_label,
            )

        # Final tally
        log_fh.write(f"\n[{_ts()}] === final tally ({cfg.name}) ===\n")
        for cell in cfg.cells:
            tid = cell["task"]
            label = cell.get("label")
            for cond in cell.get("conditions", []):
                expected = (
                    BASELINE_RUNS_DEFAULT
                    if cond.startswith("baseline_") and cond not in _NONDETERMINISTIC_BASELINES
                    else n_runs
                )
                if label:
                    cell_dir = cfg.out_root / tid / cond / label
                    display = f"{tid}/{cond}/{label}"
                else:
                    cell_dir = cfg.out_root / tid / cond
                    display = f"{tid}/{cond}"
                done = 0
                if cell_dir.is_dir():
                    done = sum(
                        1 for d in cell_dir.iterdir()
                        if d.is_dir() and d.name.startswith("run_")
                        and ".stale-" not in d.name and _is_done(d)
                    )
                log_fh.write(f"  {display}: {done}/{expected}\n")
        log_fh.write(f"[{_ts()}] sweep end\n")


if __name__ == "__main__":
    main()
