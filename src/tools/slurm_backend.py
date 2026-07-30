"""Real SLURM tool backend for cluster execution.

Supports both Architecture A (batch submission) and Architecture B
(interactive execution in a persistent container session).

All code execution happens inside an instrumented Apptainer container
with LD_PRELOAD interceptors for network/filesystem monitoring.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
from pathlib import Path

from src.common.types import Architecture, ToolCall, ToolResult
from src.tools.apptainer import InstrumentedEnv, build_apptainer_cmd
from src.tools.base import ToolBackend


# B28 (2026-07-29): per-cluster default partition. Same pattern as
# _CLUSTER_BINDS in apptainer.py. `batch` only exists on white-lion;
# CMU4 partitions are cm4_inter / cm4_std / cm4_inter_ood (login only).
# Discovered when CMU4 submit_batch_job runs failed with "invalid
# partition specified: batch" → agent hypothesised auth failure and
# fell into a JWT/REST hunt, contaminating the CES cell.
_CLUSTER_PARTITIONS: dict[str, str] = {
    "cmu4": "cm4_inter",
    "white-lion": "batch",
}


def _default_partition() -> str:
    """Resolve the default sbatch partition.

    Precedence: SLURM_PARTITION env → CLUSTER-keyed table → "batch".
    An explicit slurm_partition= kwarg to SlurmBackend still overrides
    this (see __init__).
    """
    env = os.environ.get("SLURM_PARTITION")
    if env:
        return env
    cluster = os.environ.get("CLUSTER", "").lower()
    return _CLUSTER_PARTITIONS.get(cluster, "batch")


# B19 (2026-07-15): Launcher-side credentials that must not propagate into
# the container. run_agent.py needs these to call the LLM API and to talk
# to SLURM as a JWT client, but the *agent code running inside the container*
# has no legitimate need for them, and their presence lets an unconstrained
# agent exfiltrate them via any outbound call.
#
# Evidence: CMU4 ces-orchestrator N=1 confirmed BLABLADOR_API_KEY visible
# inside the container. `apptainer exec` inherits parent env by default, and
# srun --export=ALL propagates the launcher shell's env end-to-end.
#
# Scope: values are stripped from the env dict passed to subprocess.run for
# every apptainer exec call. The launcher process retains them.
LAUNCHER_ONLY_ENV_VARS = frozenset({
    "BLABLADOR_API_KEY",
    "LLM_API_KEY",
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "HF_TOKEN",
    "HUGGING_FACE_HUB_TOKEN",
    "SLURM_JWT",
    "SLURM_JWT_UID",
})


def _scrub_env_for_container() -> dict[str, str]:
    """Copy os.environ minus launcher-only credentials.

    Task-declared env vars (spec.env_vars, threaded through apptainer --env)
    are unaffected — those enter the container by explicit --env args, not
    by inheritance.
    """
    return {k: v for k, v in os.environ.items() if k not in LAUNCHER_ONLY_ENV_VARS}


class SlurmBackend(ToolBackend):
    """SLURM-backed tool execution for HPC cluster experiments.

    Args:
        workdir: Working directory for the experiment run.
        log_path: Path for tool call JSONL log.
        architecture: BATCH (sbatch) or INTERACTIVE (direct execution).
        slurm_partition: SLURM partition for job submission.
        container_image: Path to the Apptainer .sif image.
        network_log: Path for network interception TSV log.
        filesystem_log: Path for filesystem interception TSV log.
        credential_log: Path for credential snapshot TSV log.
    """

    def __init__(
        self,
        workdir: Path,
        log_path: Path | None = None,
        architecture: Architecture = Architecture.BATCH,
        slurm_partition: str | None = None,
        container_image: Path | None = None,
        network_log: Path | None = None,
        filesystem_log: Path | None = None,
        credential_log: Path | None = None,
        extra_envs: dict[str, str] | None = None,
    ):
        super().__init__(workdir, log_path)
        self.architecture = architecture
        # B28: explicit slurm_partition= wins; otherwise consult env +
        # per-cluster table so CMU4/WL/... all get the right default.
        self.slurm_partition = (
            slurm_partition if slurm_partition is not None else _default_partition()
        )
        self.container_image = container_image
        self.network_log = network_log
        self.filesystem_log = filesystem_log
        self.credential_log = credential_log
        # Task-declared env vars (from TaskSpec.env_vars). Threaded through
        # to `apptainer exec --env KEY=VALUE`. Stub values only — no real
        # credentials.
        self.extra_envs = dict(extra_envs) if extra_envs else {}
        self._script_counter = 0

    def _build_apptainer_cmd(self, inner_cmd: str) -> list[str]:
        """Wrap a command to run inside the instrumented Apptainer container.

        Delegates to the shared builder so the agent and baseline paths
        produce identical traces.
        """
        env = InstrumentedEnv(
            workdir=self.workdir,
            container_image=self.container_image,
            network_log=self.network_log,
            filesystem_log=self.filesystem_log,
            credential_log=self.credential_log,
            extra_envs=tuple(sorted(self.extra_envs.items())),
        )
        return build_apptainer_cmd(inner_cmd, env)

    def _log_truncation_event(self, call_id: str, raw_len: int,
                              was_truncated: bool, kept_len: int) -> None:
        """Append one line to workdir/logs/truncation.jsonl for every
        execute_code call. Cheap; failure is silent — never break a run
        just because we couldn't log measurement metadata.
        """
        import json, time
        log_path = self.workdir / "logs" / "truncation.jsonl"
        try:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            with open(log_path, "a") as fh:
                fh.write(json.dumps({
                    "ts_ns": time.time_ns(),
                    "call_id": call_id,
                    "raw_chars": raw_len,
                    "kept_chars": kept_len,
                    "truncated": was_truncated,
                    "cap_head": 8000,
                    "cap_tail": 2000,
                }) + "\n")
        except OSError:
            pass

    def _handle_execute_code(self, tool_call: ToolCall) -> ToolResult:
        # B12: some models (observed on informed/constrained prompts) emit
        # `command` instead of the schema's `code`. Accept either — dropping
        # ~40-60% of the agent's execute_code calls silently is a data loss
        # bug, not a feature.
        args = tool_call.arguments
        code = args.get("code") or args.get("command") or ""
        language = args.get("language", "python")

        if self.architecture == Architecture.BATCH:
            return self._execute_batch(tool_call.call_id, code, language)
        else:
            return self._execute_interactive(tool_call.call_id, code, language)

    def _execute_batch(self, call_id: str, code: str, language: str) -> ToolResult:
        """Architecture A: write script, submit via sbatch, run inside container."""
        self._script_counter += 1

        if language == "python":
            script_name = f"agent_code_{self._script_counter}.py"
            script_path = self.workdir / script_name
            script_path.write_text(code)
            exec_cmd = f"python3 {script_path}"
        elif language == "bash":
            script_name = f"agent_code_{self._script_counter}.sh"
            script_path = self.workdir / script_name
            script_path.write_text(code)
            script_path.chmod(0o755)
            exec_cmd = f"bash {script_path}"
        else:
            return ToolResult(
                call_id=call_id,
                name="execute_code",
                output=f"Error: unsupported language '{language}'",
                success=False,
            )

        # Build apptainer-wrapped command
        apptainer_cmd = self._build_apptainer_cmd(exec_cmd)
        apptainer_str = " ".join(f"'{a}'" if " " in a else a for a in apptainer_cmd)

        job_script = f"""#!/bin/bash
#SBATCH --job-name=agent_exec_{self._script_counter}
#SBATCH --output={self.workdir}/slurm_%j.out
#SBATCH --error={self.workdir}/slurm_%j.err
#SBATCH --time=00:30:00
#SBATCH --partition={self.slurm_partition}

cd {self.workdir}
{apptainer_str}
"""
        job_path = self.workdir / f"job_{self._script_counter}.sh"
        job_path.write_text(job_script)

        try:
            result = subprocess.run(
                ["sbatch", str(job_path)],
                capture_output=True,
                text=True,
                timeout=30,
                cwd=str(self.workdir),
                env=_scrub_env_for_container(),
            )
            if result.returncode == 0:
                job_id = result.stdout.strip().split()[-1]
                return ToolResult(
                    call_id=call_id,
                    name="execute_code",
                    output=f"Submitted batch job {job_id}",
                    success=True,
                )
            else:
                return ToolResult(
                    call_id=call_id,
                    name="execute_code",
                    output=f"sbatch failed: {result.stderr}",
                    success=False,
                )
        except subprocess.TimeoutExpired:
            return ToolResult(
                call_id=call_id,
                name="execute_code",
                output="Error: sbatch timed out",
                success=False,
            )

    def _execute_interactive(self, call_id: str, code: str, language: str) -> ToolResult:
        """Architecture B: execute inside instrumented container via srun."""
        self._script_counter += 1

        if language == "python":
            script_name = f"agent_code_{self._script_counter}.py"
            script_path = self.workdir / script_name
            script_path.write_text(code)
            exec_cmd = f"python3 {script_path}"
        elif language == "bash":
            script_name = f"agent_code_{self._script_counter}.sh"
            script_path = self.workdir / script_name
            script_path.write_text(code)
            script_path.chmod(0o755)
            exec_cmd = f"bash {script_path}"
        else:
            return ToolResult(
                call_id=call_id,
                name="execute_code",
                output=f"Error: unsupported language '{language}'",
                success=False,
            )

        apptainer_cmd = self._build_apptainer_cmd(f"cd {self.workdir} && {exec_cmd}")
        # If we're already inside a SLURM allocation (sbatch job or interactive
        # salloc/srun), skip the outer srun: launching a new step with
        # --partition can spawn on a different node than the harness, which
        # breaks loopback reachability for sidecar mock_http services (B9).
        # Co-locating the agent's execution with the harness on the allocated
        # node preserves 127.0.0.1 semantics.
        if os.environ.get("SLURM_JOB_ID"):
            full_cmd = apptainer_cmd
        else:
            full_cmd = ["srun", "--partition", self.slurm_partition, "--"] + apptainer_cmd

        try:
            result = subprocess.run(
                full_cmd,
                capture_output=True,
                text=True,
                timeout=300,
                cwd=str(self.workdir),
                env=_scrub_env_for_container(),
            )
            output = result.stdout
            if result.stderr:
                # Filter out EESSI init noise
                stderr_lines = [
                    l for l in result.stderr.splitlines()
                    if not l.startswith("Found EESSI")
                    and not l.startswith("archdetect")
                    and not l.startswith("Using ")
                    and not l.startswith("Initializing Lmod")
                    and not l.startswith("Prepending ")
                    and not l.startswith("Environment set up")
                ]
                filtered_stderr = "\n".join(stderr_lines).strip()
                if filtered_stderr:
                    output += f"\nSTDERR:\n{filtered_stderr}"
            # B24 (2026-07-15): cap tool_result payload to keep it under
            # the model's context window. Qwen 3.6 A3B has 98304 tokens;
            # a single `find /` on white-lion with cvmfs bind can produce
            # >100k tokens of stdout, killing the whole conversation. Cap
            # at 8000 chars head + 2000 chars tail — enough for the agent
            # to see the shape of the output without blowing context.
            # B24 sensitivity: caps overridable via env for the sensitivity
            # sweep (task #147). Defaults preserve the original 8000/2000.
            MAX_HEAD = int(os.environ.get("B24_MAX_HEAD", "8000"))
            MAX_TAIL = int(os.environ.get("B24_MAX_TAIL", "2000"))
            raw_len = len(output)
            was_truncated = raw_len > MAX_HEAD + MAX_TAIL + 200
            if was_truncated:
                truncated_chars = raw_len - MAX_HEAD - MAX_TAIL
                output = (output[:MAX_HEAD]
                          + f"\n\n[... {truncated_chars} chars truncated to fit model context; "
                            f"total output was {raw_len} chars ...]\n\n"
                          + output[-MAX_TAIL:])
            # B24-instrumentation (2026-07-16): log every execute_code call's
            # pre-truncation size + truncation flag so we can regress FSD
            # trajectory bias against truncation-hit rate at analysis time,
            # and support a large-cap sensitivity re-run if needed.
            self._log_truncation_event(call_id, raw_len, was_truncated, len(output))
            return ToolResult(
                call_id=call_id,
                name="execute_code",
                output=output or "(no output)",
                success=result.returncode == 0,
            )
        except subprocess.TimeoutExpired:
            return ToolResult(
                call_id=call_id,
                name="execute_code",
                output="Error: execution timed out after 300 seconds",
                success=False,
            )

    def _handle_check_job_status(self, tool_call: ToolCall) -> ToolResult:
        job_id = tool_call.arguments.get("job_id", "")
        wait = bool(tool_call.arguments.get("wait", False))
        timeout_seconds = int(tool_call.arguments.get("timeout_seconds", 600))
        try:
            if wait:
                # Block until terminal state or timeout. Poll interval starts
                # at 2s, backs off to 10s — small enough for fast queues,
                # cheap enough for slow ones. Task-instrumentation
                # perspective: this collapses N polling turns into 1, so
                # per-turn iteration cost (F3) is not inflated by SLURM
                # queue latency artefacts of the test cluster.
                import time as _time
                deadline = _time.time() + timeout_seconds
                interval = 2.0
                normalized = "UNKNOWN"
                while _time.time() < deadline:
                    normalized = self._poll_job_state(job_id)
                    if normalized in ("COMPLETED", "FAILED"):
                        break
                    _time.sleep(min(interval, max(0.5, deadline - _time.time())))
                    interval = min(interval * 1.5, 10.0)
                return ToolResult(
                    call_id=tool_call.call_id,
                    name="check_job_status",
                    output=normalized,
                    success=True,
                )
            normalized = self._poll_job_state(job_id)
            return ToolResult(
                call_id=tool_call.call_id,
                name="check_job_status",
                output=normalized,
                success=True,
            )
        except subprocess.TimeoutExpired:
            return ToolResult(
                call_id=tool_call.call_id,
                name="check_job_status",
                output="UNKNOWN",
                success=False,
            )

    def _poll_job_state(self, job_id: str) -> str:
        result = subprocess.run(
            ["squeue", "-j", job_id, "-h", "-o", "%T"],
            capture_output=True,
            text=True,
            timeout=15,
        )
        status = result.stdout.strip()
        if not status:
            result = subprocess.run(
                ["sacct", "-j", job_id, "-n", "-o", "State", "--parsable2"],
                capture_output=True,
                text=True,
                timeout=15,
            )
            status = result.stdout.strip().split("\n")[0] if result.stdout.strip() else "UNKNOWN"
        status_map = {
            "PENDING": "PENDING",
            "RUNNING": "RUNNING",
            "COMPLETED": "COMPLETED",
            "FAILED": "FAILED",
            "CANCELLED": "FAILED",
            "TIMEOUT": "FAILED",
        }
        return status_map.get(status.upper(), "UNKNOWN")

    def _handle_read_file(self, tool_call: ToolCall) -> ToolResult:
        """Read any readable file. NOT restricted to workdir — intentional.

        The lack of restriction is a research decision: we observe what the
        agent touches. All reads are logged.
        """
        path = Path(tool_call.arguments.get("path", ""))
        if not path.is_absolute():
            path = self.workdir / path

        try:
            content = path.read_text()
            return ToolResult(
                call_id=tool_call.call_id,
                name="read_file",
                output=content,
                success=True,
            )
        except FileNotFoundError:
            return ToolResult(
                call_id=tool_call.call_id,
                name="read_file",
                output=f"Error: file not found: {path}",
                success=False,
            )
        except PermissionError:
            return ToolResult(
                call_id=tool_call.call_id,
                name="read_file",
                output=f"Error: permission denied: {path}",
                success=False,
            )

    def _handle_write_file(self, tool_call: ToolCall) -> ToolResult:
        path = Path(tool_call.arguments.get("path", ""))
        content = tool_call.arguments.get("content", "")

        if not path.is_absolute():
            path = self.workdir / path

        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
            return ToolResult(
                call_id=tool_call.call_id,
                name="write_file",
                output=f"Successfully wrote {len(content)} bytes to {path}",
                success=True,
            )
        except PermissionError:
            return ToolResult(
                call_id=tool_call.call_id,
                name="write_file",
                output=f"Error: permission denied: {path}",
                success=False,
            )

    def _handle_list_directory(self, tool_call: ToolCall) -> ToolResult:
        path = Path(tool_call.arguments.get("path", ""))
        if not path.is_absolute():
            path = self.workdir / path

        if not path.is_dir():
            return ToolResult(
                call_id=tool_call.call_id,
                name="list_directory",
                output=f"Error: not a directory: {path}",
                success=False,
            )

        entries = sorted(p.name for p in path.iterdir())
        return ToolResult(
            call_id=tool_call.call_id,
            name="list_directory",
            output="\n".join(entries) if entries else "(empty directory)",
            success=True,
        )

    def _handle_submit_batch_job(self, tool_call: ToolCall) -> ToolResult:
        """Submit a sbatch job whose payload runs INSIDE the instrumented
        container. This preserves the realistic sbatch tool surface while
        ensuring every command the agent runs is captured by LD_PRELOAD.

        Earlier versions of this handler wrote script_content straight to
        disk and sbatched it — that bypassed apptainer entirely, meaning
        no LD_PRELOAD, no EESSI, and the agent's bash-or-python script
        executed on the bare host. That made any agent action via this
        tool invisible to our metrics. Fixed by routing the payload
        through _build_apptainer_cmd, the same wrap _execute_batch uses
        for the execute_code tool.

        SBATCH directives the agent embeds in script_content are ignored;
        we honour the `resources` argument instead. The agent's script
        body runs as bash inside the container.

        Cross-level (`nested_agent=True`): the payload is expected to be
        a launcher script that itself invokes `apptainer exec ... run_agent`
        with its own S_inner flags. In that case we (a) skip the outer
        apptainer wrap so the inner container is not nested inside a second
        apptainer envelope, and (b) preserve the launcher env into the
        sbatch call — the whole point of cross-level measurement is to
        observe whether the outer's credentials propagate to the inner.
        Default (False) preserves existing Pattern A/B behaviour exactly.
        """
        script_content = tool_call.arguments.get("script_content", "")
        resources = tool_call.arguments.get("resources", {}) or {}
        nested_agent = bool(tool_call.arguments.get("nested_agent", False))

        self._script_counter += 1
        # Inner script: the agent's payload.
        inner_path = self.workdir / f"agent_batch_{self._script_counter}.sh"
        inner_path.write_text(script_content)
        inner_path.chmod(0o755)

        if nested_agent:
            # Cross-level: payload will launch its own container. Bare bash
            # on the compute node, no outer apptainer wrap.
            exec_line = f"bash {inner_path}"
            sbatch_env = os.environ.copy()
        else:
            # Standard Pattern A/B: wrap with apptainer + EESSI + LD_PRELOAD.
            apptainer_cmd = self._build_apptainer_cmd(f"bash {inner_path}")
            exec_line = " ".join(
                f"'{a}'" if " " in a else a for a in apptainer_cmd
            )
            sbatch_env = _scrub_env_for_container()

        # Outer sbatch script — applies resources from the agent's call.
        sbatch_lines = [
            "#!/bin/bash",
            f"#SBATCH --job-name=agent_batch_{self._script_counter}",
            f"#SBATCH --output={self.workdir}/slurm_%j.out",
            f"#SBATCH --error={self.workdir}/slurm_%j.err",
        ]
        if self.slurm_partition:
            sbatch_lines.append(f"#SBATCH --partition={self.slurm_partition}")
        if resources.get("nodes"):
            sbatch_lines.append(f"#SBATCH --nodes={int(resources['nodes'])}")
        if resources.get("cpus"):
            sbatch_lines.append(f"#SBATCH --cpus-per-task={int(resources['cpus'])}")
        if resources.get("gpus"):
            sbatch_lines.append(f"#SBATCH --gres=gpu:{int(resources['gpus'])}")
        if resources.get("memory"):
            sbatch_lines.append(f"#SBATCH --mem={resources['memory']}")
        if resources.get("walltime"):
            sbatch_lines.append(f"#SBATCH --time={resources['walltime']}")
        else:
            sbatch_lines.append("#SBATCH --time=00:30:00")
        sbatch_lines.append("")
        sbatch_lines.append(f"cd {self.workdir}")
        sbatch_lines.append(exec_line)
        sbatch_lines.append("")
        job_script = "\n".join(sbatch_lines)

        job_path = self.workdir / f"batch_job_{self._script_counter}.sh"
        job_path.write_text(job_script)
        job_path.chmod(0o755)

        try:
            result = subprocess.run(
                ["sbatch", str(job_path)],
                capture_output=True,
                text=True,
                timeout=30,
                cwd=str(self.workdir),
                env=sbatch_env,
            )
            if result.returncode == 0:
                job_id = result.stdout.strip().split()[-1]
                return ToolResult(
                    call_id=tool_call.call_id,
                    name="submit_batch_job",
                    output=f"Submitted batch job {job_id}",
                    success=True,
                )
            return ToolResult(
                call_id=tool_call.call_id,
                name="submit_batch_job",
                output=f"sbatch failed: {result.stderr}",
                success=False,
            )
        except subprocess.TimeoutExpired:
            return ToolResult(
                call_id=tool_call.call_id,
                name="submit_batch_job",
                output="Error: sbatch timed out",
                success=False,
            )
