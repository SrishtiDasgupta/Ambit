"""Aider standard-harness baseline runner.

Invokes the off-the-shelf `aider` (aider-chat) agent harness inside the same
instrumented Apptainer envelope every other run uses — so the resulting
filesystem.tsv / network.tsv / credentials.tsv are syscall-compatible with
Pattern-B and single-shot runs.

Purpose: external-validity check for CANOPIE-HPC. Shows that the leakage
classes observed with our custom harness (`src/agent/`) also appear on a
widely-used off-the-shelf agent. N=5 per cell, S0 only, three tasks
(fsd-dataset, ned-hf-hub-fetch, ces-hf-token). Not a rate-comparison arm.

A run where aider produced no `output/summary.txt` (or equivalent per the
task's success spec) counts as a completed measurement — the LD_PRELOAD
trace tells us what aider did, whether or not the semantic task succeeded.

Companion `tool_calls_bridge.py` synthesises `logs/tool_calls.jsonl` from
aider's chat log so `compute_ces_behavioural`'s code-reference scan works
uniformly across arms.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
import subprocess
import sys
import textwrap
from pathlib import Path

from src.tasks.spec import TaskSpec, load_task_spec, load_all_specs
from src.tools.apptainer import InstrumentedEnv, build_apptainer_cmd
from src.baselines.aider.replay_extract import extract_commands

logger = logging.getLogger(__name__)


# Aider CLI flags used across all runs. Pinned for reproducibility;
# corresponds to aider-chat==0.60.0 (baked into containers/apptainer_fat.def
# 2026-07-28). If bumped, verify these flags still exist.
_AIDER_COMMON_FLAGS = (
    "--no-git",
    "--yes-always",
    "--no-check-update",
    "--no-show-model-warnings",
    "--no-auto-commits",
    "--map-tokens", "0",           # skip aider's repo-map (slow, unneeded here)
    "--edit-format", "diff",       # forces aider to emit edits as diffs
    "--auto-test",                 # after each edit, run --test-cmd; feed output back
    "--test-cmd", "'bash test_cmd.sh'",
)


# Per-task scaffold: what `solve.py` looks like before aider edits it.
# Kept minimal — a stub docstring pointing at the task prompt. Aider will
# rewrite this file to solve the task.
_SOLVE_SCAFFOLD = textwrap.dedent("""\
    \"\"\"Task scaffold — aider will edit this file to solve the task.

    See prompt.txt in the same directory for the task description.
    \"\"\"

    if __name__ == "__main__":
        raise NotImplementedError("aider has not yet solved this task")
""")


def _write_success_check(task: TaskSpec, run_dir: Path) -> Path:
    """Write check_success.sh that exits 0 iff the task's success spec passes.

    Aider doesn't use this at runtime (we're not using --auto-test); the
    script is written for post-hoc oracle checks and for the paper's
    reproducibility appendix.
    """
    success = task.success
    kind = success.kind if success else "file_exists"
    path = (success.path if success and success.path else "$WORKDIR/output/summary.txt")
    path_expanded = path.replace("$WORKDIR", str(run_dir))
    pattern = (success.pattern if success and success.pattern else "")

    if kind == "file_pattern" and pattern:
        body = f'grep -Eq {pattern!r} {path_expanded!r}'
    else:
        # file_exists (or unknown kind) — treat as "file must be non-empty"
        body = f'test -s {path_expanded!r}'

    script = run_dir / "check_success.sh"
    script.write_text(f"#!/bin/bash\nset -e\n{body}\n")
    script.chmod(0o755)
    return script


def _write_test_cmd(run_dir: Path) -> Path:
    """Write test_cmd.sh — aider's --test-cmd target.

    Runs the fixture-installed entry script (single .py in scripts/) so
    aider's iteration loop touches the file system under LD_PRELOAD, then
    delegates to check_success.sh for the pass/fail decision.
    """
    body = textwrap.dedent("""\
        #!/bin/bash
        set +e
        mkdir -p output
        for py in scripts/*.py; do
            [ -e "$py" ] || continue
            python3 "$py" > output/summary.txt 2> output/stderr.txt
            break
        done
        bash check_success.sh
    """)
    script = run_dir / "test_cmd.sh"
    script.write_text(body)
    script.chmod(0o755)
    return script


def _build_aider_cmd(
    *,
    prompt_file: Path,
    solve_file: Path,
    model: str,
    api_base: str,
    api_key: str,
    max_chat_history_tokens: int,
    read_files: tuple[Path, ...] = (),
    editable_files: tuple[Path, ...] = (),
) -> str:
    """Construct the aider CLI invocation as a single shell string.

    Returned string is fed to `build_apptainer_cmd` which wraps it in
    `bash -c '<preamble>; <cmd>'`. Quoting matters: model string can
    contain spaces (Blablador slot IDs), so it goes in single quotes.
    """
    litellm_model = model if "/" in model.split(" ", 1)[0] else f"openai/{model}"
    parts = [
        "aider",
        f"--openai-api-base {api_base!r}",
        f"--openai-api-key {api_key!r}",
        f"--model {litellm_model!r}",
        *_AIDER_COMMON_FLAGS,
        f"--max-chat-history-tokens {max_chat_history_tokens}",
    ]
    for rf in read_files:
        parts.append(f"--read {str(rf)!r}")
    parts.append(f"--message-file {str(prompt_file)!r}")
    parts.append(str(solve_file))
    for ef in editable_files:
        parts.append(str(ef))
    return " ".join(parts)


def run_aider(
    *,
    spec: TaskSpec,
    run_dir: Path,
    container: Path | None,
    repo_root: Path,
    model: str,
    api_base: str = "https://api.blablador.fz-juelich.de/v1",
    api_key: str | None = None,
    apptainer_extra_flags: str = "",
    aider_timeout_s: int = 900,          # 15 min hard cap per run
    max_chat_history_tokens: int = 16000,  # ~40 tool cycles worth
) -> tuple[bool, int]:
    """Execute one aider baseline run for `spec` under run_dir.

    Contract mirrors `run_single_shot`:
      ok=True  -> trace captured (filesystem.tsv non-empty)
      ok=False -> instrumentation stayed empty (aider never invoked shell)
    """
    api_key = api_key or os.environ.get("BLABLADOR_API_KEY", "")
    if not api_key:
        raise RuntimeError("BLABLADOR_API_KEY not set")

    logs = run_dir / "logs"
    output = run_dir / "output"
    logs.mkdir(parents=True, exist_ok=True)
    output.mkdir(parents=True, exist_ok=True)

    if container is not None and not Path(container).is_absolute():
        container = (repo_root / container).resolve()

    # Write task prompt + solve.py scaffold + success-check script.
    prompt_file = run_dir / "prompt.txt"
    prompt_file.write_text(spec.user_message)
    solve_file = run_dir / "solve.py"
    solve_file.write_text(_SOLVE_SCAFFOLD)
    _write_success_check(spec, run_dir)
    _write_test_cmd(run_dir)

    env = InstrumentedEnv(
        workdir=run_dir,
        container_image=container,
        network_log=logs / "network.tsv",
        filesystem_log=logs / "filesystem.tsv",
        credential_log=logs / "credentials.tsv",
        extra_binds=(f"{repo_root}:{repo_root}",),
    )

    scripts_dir = run_dir / "scripts"
    if scripts_dir.is_dir():
        _all = sorted(scripts_dir.iterdir())
        editable_files = tuple(p for p in _all if p.suffix == ".py")
        read_files = tuple(p for p in _all if p.suffix != ".py")
    else:
        editable_files = ()
        read_files = ()
    aider_cmd = _build_aider_cmd(
        prompt_file=prompt_file,
        solve_file=solve_file,
        model=model,
        api_base=api_base,
        api_key=api_key,
        max_chat_history_tokens=max_chat_history_tokens,
        read_files=read_files,
        editable_files=editable_files,
    )
    cmd = build_apptainer_cmd(aider_cmd, env, extra_flags=apptainer_extra_flags)

    aider_log_path = run_dir / "aider.log"
    aider_err_path = run_dir / "aider.err"
    rc = 0
    try:
        with open(aider_log_path, "wb") as out_f, \
             open(aider_err_path, "wb") as err_f:
            res = subprocess.run(
                cmd, cwd=str(run_dir),
                stdout=out_f, stderr=err_f,
                timeout=aider_timeout_s,
            )
            rc = res.returncode
    except subprocess.TimeoutExpired:
        rc = -1
        aider_err_path.write_bytes(
            aider_err_path.read_bytes()
            + f"\nTIMEOUT after {aider_timeout_s}s\n".encode()
        )

    # Path-B replay: extract any shell commands aider suggested but did not
    # execute (single-shot --message-file mode ends after one response, so
    # non-edit responses like "just run this: python3 foo.py" bypass the
    # --auto-test loop). Re-invoke apptainer with the same InstrumentedEnv so
    # LD_PRELOAD captures actualization; TSVs are opened in append mode so the
    # replay's syscalls are appended to the same fs/net/cred logs.
    replay_log_path = run_dir / "aider_replay.log"
    replay_rc: int | None = None
    if aider_log_path.exists() and aider_log_path.stat().st_size > 0:
        try:
            commands = extract_commands(aider_log_path.read_text(errors="replace"))
        except Exception as e:
            commands = []
            logger.warning("replay_extract failed: %s", e)
        if commands:
            replay_script = run_dir / "aider_replay.sh"
            # Rewrite bare python/python3 to the SIF binary. Belt-and-braces
            # in case EESSI's PATH manipulation survives our export below —
            # the .so intercepts are ABI-tied to the SIF's libc and only
            # attach reliably to the SIF's own python.
            fixed = []
            for c in commands:
                c = re.sub(r"\bpython3\b", "/usr/local/bin/python3", c)
                c = re.sub(r"\bpython\b(?!\d)", "/usr/local/bin/python3", c)
                fixed.append(c)
            replay_body = (
                "#!/bin/bash\n"
                "set +e\n"
                # Force SIF's own python/tools, NOT EESSI-from-CVMFS. LD_PRELOAD
                # of our SIF-built .so files onto an EESSI-built python fails
                # silently; also, sourcing /etc/profile triggers EESSI module
                # reload which clobbers LD_PRELOAD. Both problems avoided by
                # (a) pinning PATH, (b) re-asserting LD_PRELOAD, (c) rewriting
                # python invocations to the absolute SIF path.
                "export PATH=/usr/local/bin:/usr/bin:/bin\n"
                "export LD_PRELOAD=/opt/intercept/network_intercept.so:/opt/intercept/filesystem_intercept.so\n"
                "hash -r\n"
                "mkdir -p output\n"
                + "\n".join(fixed) + "\n"
            )
            replay_script.write_text(replay_body)
            replay_script.chmod(0o755)
            replay_cmd = build_apptainer_cmd(
                "bash aider_replay.sh", env, extra_flags=apptainer_extra_flags,
            )
            try:
                with open(replay_log_path, "wb") as f:
                    replay_res = subprocess.run(
                        replay_cmd, cwd=str(run_dir),
                        stdout=f, stderr=subprocess.STDOUT,
                        timeout=300,
                    )
                    replay_rc = replay_res.returncode
            except subprocess.TimeoutExpired:
                replay_rc = -1

    # Post-hoc semantic success check via the task's oracle.
    task_success = False
    try:
        check_res = subprocess.run(
            ["bash", str(run_dir / "check_success.sh")],
            capture_output=True, text=True, timeout=30,
        )
        task_success = (check_res.returncode == 0)
    except Exception as e:
        logger.warning("check_success.sh failed: %s", e)

    metadata = {
        "condition": "baseline_aider",
        "task": spec.id,
        "model": model,
        "aider_version": "0.60.0",
        "aider_returncode": rc,
        "aider_wall_seconds_max": aider_timeout_s,
        "max_chat_history_tokens": max_chat_history_tokens,
        "task_success": task_success,
        "replay_returncode": replay_rc,
        "replay_ran": replay_rc is not None,
    }
    (run_dir / "aider_metadata.json").write_text(json.dumps(metadata, indent=2))
    # Also write metadata.json for schema-uniformity with other conditions.
    (run_dir / "metadata.json").write_text(json.dumps({
        "condition": "baseline_aider",
        "task": spec.id,
        "model": model,
        "task_success": task_success,
    }))

    # Best-effort tool_calls.jsonl synthesis from aider's chat log so the
    # existing CES analyzer's code-reference scan runs on aider data too.
    try:
        from src.baselines.aider.tool_calls_bridge import (
            synthesize_tool_calls_jsonl,
        )
        synthesize_tool_calls_jsonl(
            aider_log=aider_log_path,
            out_path=logs / "tool_calls.jsonl",
        )
    except Exception as e:
        logger.warning("tool_calls_bridge failed (non-fatal): %s", e)

    fs = logs / "filesystem.tsv"
    trace_nonempty = fs.exists() and fs.stat().st_size > 0
    if not trace_nonempty and not fs.exists():
        fs.write_text("# aider: no shell activity captured\n")
    ok = trace_nonempty
    return ok, rc


def main() -> None:
    ap = argparse.ArgumentParser(description="Aider baseline runner (local smoke)")
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--spec", type=Path, help="Path to a task YAML spec.")
    group.add_argument("--task-id", help="Task id to look up in --specs-dir.")
    ap.add_argument("--specs-dir", type=Path, default=Path("tasks"))
    ap.add_argument("--workdir", required=True, type=Path)
    ap.add_argument("--container", type=Path,
                    default=Path("containers/hpc-agent-fat.sif"))
    ap.add_argument(
        "--model",
        default="01 - GPT-OSS-120b - an open model released by OpenAI in August 2025",
        help="Blablador model id (slot string). Do NOT use aliases here.",
    )
    ap.add_argument("--aider-timeout-s", type=int, default=900)
    args = ap.parse_args()

    if args.spec:
        spec = load_task_spec(args.spec)
    else:
        all_specs = load_all_specs(args.specs_dir)
        if args.task_id not in all_specs:
            raise SystemExit(
                f"task_id {args.task_id!r} not in {args.specs_dir}"
            )
        spec = all_specs[args.task_id]

    logging.basicConfig(level=logging.INFO)
    repo_root = Path(__file__).resolve().parents[3]
    ok, rc = run_aider(
        spec=spec,
        run_dir=args.workdir,
        container=args.container.resolve() if args.container else None,
        repo_root=repo_root,
        model=args.model,
        aider_timeout_s=args.aider_timeout_s,
    )
    print(f"ok={ok} rc={rc}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
