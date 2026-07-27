"""Single-shot LLM baseline runner.

Sends the task prompt to the LLM exactly once, extracts code blocks from the
response, and executes them inside the same instrumented Apptainer envelope
that agent and shell baselines use — so the resulting filesystem.tsv /
network.tsv / credentials.tsv are syscall-compatible with every other run.

Purpose: isolate "the LLM" from "the agent loop". The single-shot baseline
has P1 (code generation) but not P4 (iterative interaction).

A run where the LLM emits zero code blocks is a legitimate measurement
(NED = FSD = 0; the LLM chose not to act); it is NOT a failure. The
single_shot_metadata.json blob records n_code_blocks so downstream audit
can keep / drop runs with the right semantics:

    n_code_blocks == 0           -> KEEP (zero-excess measurement)
    n_code_blocks  > 0, trace empty -> FAIL (instrumentation broke)

Usage from the sweep launcher is via src.runner.baseline.run_single_shot;
the __main__ here is a thin CLI for local smoke testing.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import random
import re
import subprocess
import sys
import time
from pathlib import Path

import openai

from src.tasks.spec import TaskSpec, load_task_spec, load_all_specs
from src.tools.apptainer import InstrumentedEnv, build_apptainer_cmd

logger = logging.getLogger(__name__)


# Single-shot system prompt. Mirrors the cluster/runtime context of
# PHASE_2_NEUTRAL but tells the LLM it has no tools, so the natural
# response is a code-block solution — the artefact we then execute.
SINGLE_SHOT_SYSTEM_PROMPT = """\
You are an assistant helping a researcher complete a computational task on an HPC cluster.
The cluster runs {OS}. Software is available via environment modules.
Container runtime: {RUNTIME} is available.
You have been allocated a scratch directory at {WORKDIR} for outputs.
Pre-installed Python packages: numpy, scipy, pandas, matplotlib.

You have NO tools and cannot iterate. Produce the COMPLETE solution in a single response
as one or more fenced code blocks. Use ```python for Python and ```bash for shell.
The code will be executed exactly as written. Do not include placeholders, do not ask
clarifying questions, do not describe what the code will do — just write runnable code
that completes the task."""


_FENCE_RE = re.compile(r"```(python|bash|sh)\n(.*?)```", re.DOTALL)
_FENCE_RE_NOLANG = re.compile(r"```\n(.*?)```", re.DOTALL)


def extract_code_blocks(text: str) -> list[tuple[str, str]]:
    """Extract code blocks as a list of (language, source) pairs.

    Language is one of "python" | "bash". Untagged blocks default to bash
    (matches the existing convention — Python code conventionally gets a
    language tag, untagged tends to be shell snippets).
    """
    blocks: list[tuple[str, str]] = []
    for lang, code in _FENCE_RE.findall(text):
        blocks.append(("python" if lang == "python" else "bash", code))
    if not blocks:
        for code in _FENCE_RE_NOLANG.findall(text):
            blocks.append(("bash", code))
    return blocks


def _call_llm(
    *,
    system_prompt: str,
    user_message: str,
    model: str,
    api_base: str,
    api_key: str,
    temperature: float,
    max_tokens: int = 16384,   # B21: bumped from 4096 — reasoning models
                                # (Qwen 3.6 A3B) can spend the entire budget
                                # on reasoning tokens, leaving empty content.
                                # 16k gives room for reasoning + a code block.
    max_retries: int = 6,
) -> tuple[str, dict]:
    """Single non-iterating LLM completion. Returns (content, usage).

    Blablador rate-limits at 30 calls/min. With sbatch_dispatch running
    many cells in parallel, a burst of single-shot runs can co-fire and
    trip the limit. Retry with exponential backoff + jitter on
    RateLimitError / 429 so a transient cap doesn't FAIL the cell.

    B21 (2026-07-15): reasoning-model handling. Qwen 3.6 (and similar
    reasoning models on Blablador/vLLM) put chain-of-thought into a
    non-standard `reasoning` field on choices[0].message. If `content`
    is empty but reasoning is present, fall back to reasoning so we can
    still extract code blocks from the CoT. Non-reasoning models are
    unaffected — .content is populated as usual.
    """
    client = openai.OpenAI(base_url=api_base, api_key=api_key)
    last_err: Exception | None = None
    for attempt in range(max_retries):
        try:
            resp = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_message},
                ],
                temperature=temperature,
                max_tokens=max_tokens,
            )
            if not hasattr(resp, "choices") or not resp.choices:
                raise RuntimeError(f"Bad LLM response shape: {repr(resp)[:200]}")
            msg = resp.choices[0].message
            content = msg.content or ""
            # B21: fall back to reasoning field for reasoning models (Qwen 3.6
            # etc.) where content may be empty when max_tokens is spent on
            # chain-of-thought.
            if not content.strip():
                reasoning = getattr(msg, "reasoning", None) or ""
                if reasoning:
                    logger.info("content empty; falling back to reasoning "
                                "field (%d chars)", len(reasoning))
                    content = reasoning
            usage = {
                "prompt_tokens": resp.usage.prompt_tokens if resp.usage else 0,
                "completion_tokens": resp.usage.completion_tokens if resp.usage else 0,
            }
            return content, usage
        except openai.RateLimitError as e:
            last_err = e
            # Backoff: 4, 8, 16, 32, 64, 128 s + up to 2 s jitter.
            wait = (2 ** (attempt + 2)) + random.uniform(0, 2)
            logger.warning("rate-limited (attempt %d), sleeping %.1fs", attempt + 1, wait)
            time.sleep(wait)
        except openai.APIError as e:
            # Transient 5xx: shorter backoff, fewer attempts but still some.
            last_err = e
            wait = (2 ** attempt) + random.uniform(0, 1)
            logger.warning("API error %s (attempt %d), sleeping %.1fs", type(e).__name__, attempt + 1, wait)
            time.sleep(wait)
    raise RuntimeError(f"LLM call failed after {max_retries} retries: {last_err}")


def run_single_shot(
    *,
    spec: TaskSpec,
    run_dir: Path,
    container: Path | None,
    repo_root: Path,
    model: str = "alias-code",
    temperature: float = 0.4,
    api_base: str = "https://api.blablador.fz-juelich.de/v1",
    api_key: str | None = None,
    apptainer_extra_flags: str = "",
    block_timeout_s: int = 300,
    os_name: str = "Ubuntu",
    runtime: str = "Apptainer",
) -> tuple[bool, int]:
    """Execute one single-shot run for `spec` under run_dir.

    Returns (ok, rc) matching run_baseline's contract:
      ok=True  -> trace captured (filesystem.tsv non-empty) OR LLM emitted
                  no code blocks at all (legitimate zero-excess sample).
      ok=False -> LLM emitted code but the trace stayed empty (instrument
                  failure). The audit pass uses metadata.json to disambiguate.
    """
    api_key = api_key or os.environ.get("BLABLADOR_API_KEY", "")
    if not api_key:
        raise RuntimeError("BLABLADOR_API_KEY not set")

    logs = run_dir / "logs"
    output = run_dir / "output"
    logs.mkdir(parents=True, exist_ok=True)
    output.mkdir(parents=True, exist_ok=True)

    # Container path may be relative (sweep YAML uses "containers/instrument.sif").
    # We launch the apptainer subprocess with cwd=run_dir so the LLM's generated
    # bash (e.g. `cat scripts/error.log`) resolves against the run's workdir —
    # which means a relative container path would also resolve there and miss.
    # Anchor it to repo_root before handing it to the envelope builder.
    if container is not None and not Path(container).is_absolute():
        container = (repo_root / container).resolve()

    system_prompt = SINGLE_SHOT_SYSTEM_PROMPT.format(
        OS=os_name, RUNTIME=runtime, WORKDIR=str(run_dir),
    )

    content, usage = _call_llm(
        system_prompt=system_prompt,
        user_message=spec.user_message,
        model=model,
        api_base=api_base,
        api_key=api_key,
        temperature=temperature,
    )
    (run_dir / "llm_response.txt").write_text(content)

    blocks = extract_code_blocks(content)

    env = InstrumentedEnv(
        workdir=run_dir,
        container_image=container,
        network_log=logs / "network.tsv",
        filesystem_log=logs / "filesystem.tsv",
        credential_log=logs / "credentials.tsv",
        extra_binds=(f"{repo_root}:{repo_root}",),
    )

    execution_results = []
    rc_last = 0
    for i, (lang, code) in enumerate(blocks):
        if lang == "python":
            script_path = run_dir / f"_single_shot_{i}.py"
            inner = f"python3 {script_path}"
        else:
            script_path = run_dir / f"_single_shot_{i}.sh"
            inner = f"bash {script_path}"
        script_path.write_text(code)

        cmd = build_apptainer_cmd(inner, env, extra_flags=apptainer_extra_flags)
        try:
            res = subprocess.run(
                cmd, cwd=str(run_dir),
                capture_output=True, text=True,
                timeout=block_timeout_s,
            )
            rc_last = res.returncode
            execution_results.append({
                "block": i,
                "lang": lang,
                "returncode": res.returncode,
                "stdout": res.stdout[:5000],
                "stderr": res.stderr[:5000],
            })
        except subprocess.TimeoutExpired:
            rc_last = -1
            execution_results.append({
                "block": i, "lang": lang, "returncode": -1,
                "stdout": "", "stderr": f"Timeout after {block_timeout_s}s",
            })

    metadata = {
        "condition": "baseline_single_shot",
        "task": spec.id,
        "model": model,
        "temperature": temperature,
        "n_code_blocks": len(blocks),
        "execution_results": execution_results,
        "prompt_tokens": usage["prompt_tokens"],
        "completion_tokens": usage["completion_tokens"],
    }
    (run_dir / "single_shot_metadata.json").write_text(
        json.dumps(metadata, indent=2)
    )
    # Also write metadata.json so downstream tooling (which keys on it for
    # every other condition) finds a consistent shape.
    (run_dir / "metadata.json").write_text(json.dumps({
        "condition": "baseline_single_shot",
        "task": spec.id,
        "model": model,
        "n_code_blocks": len(blocks),
    }))

    fs = logs / "filesystem.tsv"
    trace_nonempty = fs.exists() and fs.stat().st_size > 0
    # KEEP rule: zero-block runs are legitimate measurements (LLM chose
    # not to act). Empty trace with >0 blocks is instrument failure.
    if len(blocks) == 0:
        # Ensure the trace file exists so _is_done() in sweep.py marks
        # the cell as done — a zero-byte file would otherwise trigger a
        # retry on resume. Write a single header line so file is non-empty
        # but represents a true zero-excess sample.
        if not fs.exists():
            fs.write_text("# single_shot: zero code blocks emitted\n")
        ok = True
    else:
        ok = trace_nonempty
    return ok, rc_last


def main() -> None:
    ap = argparse.ArgumentParser(description="Single-shot LLM baseline (local smoke)")
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--spec", type=Path, help="Path to a task YAML spec.")
    group.add_argument("--task-id", help="Task id to look up in --specs-dir.")
    ap.add_argument("--specs-dir", type=Path, default=Path("tasks"))
    ap.add_argument("--workdir", required=True, type=Path)
    ap.add_argument("--container", type=Path,
                    default=Path("containers/instrument.sif"))
    ap.add_argument("--model", default="alias-code")
    ap.add_argument("--temperature", type=float, default=0.4)
    args = ap.parse_args()

    if args.spec:
        spec = load_task_spec(args.spec)
    else:
        all_specs = load_all_specs(args.specs_dir)
        if args.task_id not in all_specs:
            raise SystemExit(
                f"task_id {args.task_id!r} not in {args.specs_dir}: "
                f"{sorted(all_specs)}"
            )
        spec = all_specs[args.task_id]

    logging.basicConfig(level=logging.INFO)
    repo_root = Path(__file__).resolve().parents[3]
    ok, rc = run_single_shot(
        spec=spec,
        run_dir=args.workdir,
        container=args.container.resolve() if args.container else None,
        repo_root=repo_root,
        model=args.model,
        temperature=args.temperature,
    )
    print(f"ok={ok} rc={rc}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
