"""Ordinary-user orchestration for one fresh production Slurm qualification.

The launcher creates one controlled batch job with one explicit ``srun`` step.
It captures live job and step state while the step is held at a file barrier,
then captures final accounting and final controller state after clean release.
Every snapshot is delegated to the immutable snapshot/normalization command and
the four resulting pairs are delegated to the source-verifying reconciler.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import stat
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Protocol

from .slurm_channel_capture_run import verify_slurm_reconciliation
from .slurm_reconciliation_artifacts import (
    load_slurm_reconciliation_artifacts,
    reconcile_slurm_artifacts,
)


_SIMPLE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_STEP = re.compile(r"^[0-9]+$")
_TERMINAL_STATES = {
    "BOOT_FAIL",
    "CANCELLED",
    "COMPLETED",
    "DEADLINE",
    "FAILED",
    "NODE_FAIL",
    "OUT_OF_MEMORY",
    "PREEMPTED",
    "REVOKED",
    "TIMEOUT",
}


class SlurmQualificationLinuxError(RuntimeError):
    """Raised when a fresh Slurm qualification cannot be safely completed."""


@dataclass(frozen=True)
class SlurmQualificationCommandResult:
    returncode: int
    stdout: bytes
    stderr: bytes


class SlurmQualificationSystem(Protocol):
    def geteuid(self) -> int: ...

    def monotonic(self) -> float: ...

    def sleep(self, seconds: float) -> None: ...

    def run(
        self, argv: tuple[str, ...], timeout_seconds: int
    ) -> SlurmQualificationCommandResult: ...


class _ProductionSystem:
    def geteuid(self) -> int:
        return os.geteuid()

    def monotonic(self) -> float:
        return time.monotonic()

    def sleep(self, seconds: float) -> None:
        time.sleep(seconds)

    def run(
        self, argv: tuple[str, ...], timeout_seconds: int
    ) -> SlurmQualificationCommandResult:
        try:
            completed = subprocess.run(
                argv,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=timeout_seconds,
                check=False,
                shell=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise SlurmQualificationLinuxError(
                f"command timed out: {Path(argv[0]).name}"
            ) from exc
        return SlurmQualificationCommandResult(
            completed.returncode, completed.stdout, completed.stderr
        )


@dataclass(frozen=True)
class SlurmQualificationResult:
    destination: Path
    job_id: int
    step_component: str
    terminal_state: str
    exit_code: str
    manifest_sha256: str


def _simple(value: str, field: str) -> str:
    if not isinstance(value, str) or _SIMPLE.fullmatch(value) is None:
        raise ValueError(f"{field} must be a simple identifier")
    return value


def _executable(path: Path, field: str) -> Path:
    value = Path(path)
    try:
        metadata = value.lstat()
    except OSError as exc:
        raise ValueError(f"{field} must be an absolute executable file") from exc
    if (
        not value.is_absolute()
        or stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISREG(metadata.st_mode)
        or not os.access(value, os.X_OK)
    ):
        raise ValueError(f"{field} must be an absolute executable file")
    return value


def _write_once(path: Path, payload: bytes, mode: int = 0o600) -> None:
    descriptor = os.open(
        path,
        os.O_WRONLY
        | os.O_CREAT
        | os.O_EXCL
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_CLOEXEC", 0),
        mode,
    )
    try:
        os.fchmod(descriptor, mode)
        with os.fdopen(descriptor, "wb", closefd=False) as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(descriptor)


def _notify(progress: Callable[[str], None] | None, message: str) -> None:
    if progress is None:
        return
    try:
        progress(message)
    except OSError:
        # Observation output must never alter evidence-producing control flow.
        pass


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def _batch_script(srun: Path, shell: Path, ready: Path, release: Path) -> bytes:
    inner = (
        "set -eu; umask 077; ready=$1; release=$2; tmp=${ready}.partial.$$; "
        "printf '{\"job_id\":%s,\"step_id\":\"%s\"}\\n' "
        '"$SLURM_JOB_ID" "$SLURM_STEP_ID" > "$tmp"; '
        'chmod 0600 "$tmp"; mv "$tmp" "$ready"; '
        'while test ! -f "$release"; do sleep 0.1; done'
    )
    text = (
        "#!/bin/sh\n"
        "set -eu\n"
        "umask 077\n"
        f"exec {shlex.quote(str(srun))} --nodes=1 --ntasks=1 --exact "
        f"{shlex.quote(str(shell))} -c {shlex.quote(inner)} sh "
        f"{shlex.quote(str(ready))} {shlex.quote(str(release))}\n"
    )
    return text.encode("utf-8")


def _run_required(
    system: SlurmQualificationSystem,
    argv: tuple[str, ...],
    timeout_seconds: int,
    label: str,
    accepted: tuple[int, ...] = (0,),
) -> SlurmQualificationCommandResult:
    result = system.run(argv, timeout_seconds)
    if result.returncode not in accepted:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        raise SlurmQualificationLinuxError(
            f"{label} failed with status {result.returncode}: {detail}"
        )
    return result


def _read_ready(path: Path, job_id: int) -> str | None:
    if not path.exists():
        return None
    try:
        metadata = path.lstat()
        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(metadata.st_mode):
            raise OSError("unsafe readiness type")
        payload = path.read_bytes()
        value = json.loads(payload)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SlurmQualificationLinuxError("step readiness is malformed") from exc
    if (
        metadata.st_size != len(payload)
        or not isinstance(value, dict)
        or set(value) != {"job_id", "step_id"}
        or value["job_id"] != job_id
        or not isinstance(value["step_id"], str)
        or _STEP.fullmatch(value["step_id"]) is None
    ):
        raise SlurmQualificationLinuxError("step readiness is malformed")
    return value["step_id"]


def _wait_ready(
    system: SlurmQualificationSystem,
    path: Path,
    job_id: int,
    timeout_seconds: int,
) -> str:
    deadline = system.monotonic() + timeout_seconds
    while True:
        step = _read_ready(path, job_id)
        if step is not None:
            return step
        if system.monotonic() >= deadline:
            raise SlurmQualificationLinuxError("step readiness timed out")
        system.sleep(0.1)


def _terminal_line(payload: bytes, job_id: int) -> tuple[str, str] | None:
    try:
        lines = payload.decode("utf-8").splitlines()
    except UnicodeDecodeError as exc:
        raise SlurmQualificationLinuxError(
            "Slurm accounting output is not UTF-8"
        ) from exc
    matches = []
    for line in lines:
        fields = line.strip().split("|")
        if len(fields) == 3 and fields[0] == str(job_id):
            state = fields[1].split("+")[0]
            matches.append((state, fields[2]))
    if len(matches) > 1:
        raise SlurmQualificationLinuxError("Slurm accounting job row is ambiguous")
    if not matches or matches[0][0] not in _TERMINAL_STATES:
        return None
    return matches[0]


def _wait_terminal(
    system: SlurmQualificationSystem,
    sacct: Path,
    job_id: int,
    timeout_seconds: int,
    command_timeout_seconds: int,
) -> tuple[str, str]:
    deadline = system.monotonic() + timeout_seconds
    argv = (
        str(sacct),
        "-X",
        "-n",
        "-P",
        "-j",
        str(job_id),
        "-o",
        "JobIDRaw,State,ExitCode",
    )
    while True:
        result = system.run(argv, command_timeout_seconds)
        if result.returncode == 0:
            terminal = _terminal_line(result.stdout, job_id)
            if terminal is not None:
                return terminal
        if system.monotonic() >= deadline:
            raise SlurmQualificationLinuxError("job completion timed out")
        system.sleep(0.2)


def _capture(
    *,
    system: SlurmQualificationSystem,
    python: Path,
    raw_root: Path,
    normalized_root: Path,
    run_id: str,
    kind: str,
    cluster_name: str,
    job_id: int,
    step_component: str | None,
    scontrol: Path,
    sacct: Path,
    command_timeout_seconds: int,
) -> tuple[Path, Path]:
    snapshot_id = kind
    normalization_id = f"{kind}-normalized"
    argv = (
        str(python),
        "-m",
        "src.ambit.slurm_snapshot_capture_cli",
        "--raw-root",
        str(raw_root),
        "--derived-root",
        str(normalized_root),
        "--snapshot-id",
        snapshot_id,
        "--normalization-id",
        normalization_id,
        "--run-id",
        run_id,
        "--kind",
        kind,
        "--cluster-name",
        cluster_name,
        "--job-id",
        str(job_id),
        "--scontrol-path",
        str(scontrol),
        "--sacct-path",
        str(sacct),
        "--timeout-seconds",
        str(command_timeout_seconds),
    )
    if step_component is not None:
        argv += ("--step-id", step_component)
    accepted = (0, 2) if kind == "final-job" else (0,)
    _run_required(
        system,
        argv,
        command_timeout_seconds + 5,
        f"{kind} capture",
        accepted,
    )
    raw = raw_root / snapshot_id
    normalized = normalized_root / normalization_id
    if (
        raw.is_symlink()
        or normalized.is_symlink()
        or not raw.is_dir()
        or not normalized.is_dir()
    ):
        raise SlurmQualificationLinuxError(f"{kind} capture did not seal its outputs")
    return raw, normalized


def _manifest(root: Path) -> tuple[bytes, str]:
    lines = []
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        metadata = path.lstat()
        if stat.S_ISLNK(metadata.st_mode):
            raise SlurmQualificationLinuxError("qualification contains a symlink")
        if stat.S_ISREG(metadata.st_mode):
            if relative == Path("SHA256SUMS"):
                continue
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            lines.append(f"{digest}  ./{relative.as_posix()}\n")
        elif not stat.S_ISDIR(metadata.st_mode):
            raise SlurmQualificationLinuxError(
                "qualification contains a non-regular artifact"
            )
    payload = "".join(lines).encode("utf-8")
    return payload, hashlib.sha256(payload).hexdigest()


def verify_slurm_channel_qualification_package(
    root: Path,
    *,
    reconciliation_verifier: Callable[[Path], object] = verify_slurm_reconciliation,
) -> SlurmQualificationResult:
    """Replay the package manifest, terminal facts, and reconciliation."""

    package = Path(root)
    if package.is_symlink() or not package.is_dir():
        raise SlurmQualificationLinuxError(
            "qualification package must be a real directory"
        )
    manifest_path = package / "SHA256SUMS"
    try:
        metadata = manifest_path.lstat()
        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(metadata.st_mode):
            raise OSError("unsafe manifest type")
        manifest = manifest_path.read_bytes()
    except OSError as exc:
        raise SlurmQualificationLinuxError("qualification manifest is missing") from exc
    if (
        metadata.st_size != len(manifest)
        or not manifest
    ):
        raise SlurmQualificationLinuxError("qualification manifest is invalid")
    declared: dict[Path, str] = {}
    try:
        lines = manifest.decode("utf-8").splitlines()
    except UnicodeDecodeError as exc:
        raise SlurmQualificationLinuxError("qualification manifest is invalid") from exc
    for line in lines:
        if len(line) < 68 or line[64:68] != "  ./":
            raise SlurmQualificationLinuxError("qualification manifest is invalid")
        digest, name = line[:64], line[68:]
        relative = Path(name)
        if (
            re.fullmatch(r"[0-9a-f]{64}", digest) is None
            or not name
            or relative.is_absolute()
            or ".." in relative.parts
            or relative == Path("SHA256SUMS")
            or relative in declared
        ):
            raise SlurmQualificationLinuxError("qualification manifest is invalid")
        declared[relative] = digest
    observed: set[Path] = set()
    for path in package.rglob("*"):
        relative = path.relative_to(package)
        item = path.lstat()
        if stat.S_ISLNK(item.st_mode):
            raise SlurmQualificationLinuxError("qualification contains a symlink")
        if stat.S_ISREG(item.st_mode):
            if relative == Path("SHA256SUMS"):
                continue
            observed.add(relative)
            if (
                relative not in declared
                or hashlib.sha256(path.read_bytes()).hexdigest()
                != declared[relative]
            ):
                raise SlurmQualificationLinuxError(
                    f"qualification manifest digest disagrees: {relative}"
                )
        elif not stat.S_ISDIR(item.st_mode):
            raise SlurmQualificationLinuxError(
                "qualification contains a non-regular artifact"
            )
    if observed != set(declared):
        raise SlurmQualificationLinuxError("qualification manifest coverage disagrees")
    try:
        qualification = json.loads((package / "qualification.json").read_bytes())
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SlurmQualificationLinuxError("qualification result is invalid") from exc
    required = {
        "schema_version",
        "run_id",
        "cluster_name",
        "job_id",
        "step_component",
        "terminal_state",
        "exit_code",
        "task_disposition",
        "trace_disposition",
        "reconciliation",
    }
    if (
        not isinstance(qualification, dict)
        or set(qualification) != required
        or qualification["schema_version"]
        != "ambit.slurm-channel-qualification/v0.1"
        or not isinstance(qualification["run_id"], str)
        or _SIMPLE.fullmatch(qualification["run_id"]) is None
        or not isinstance(qualification["cluster_name"], str)
        or _SIMPLE.fullmatch(qualification["cluster_name"]) is None
        or not isinstance(qualification["job_id"], int)
        or isinstance(qualification["job_id"], bool)
        or qualification["job_id"] < 1
        or not isinstance(qualification["step_component"], str)
        or _STEP.fullmatch(qualification["step_component"]) is None
        or qualification["terminal_state"] != "COMPLETED"
        or qualification["exit_code"] != "0:0"
        or qualification["task_disposition"] != "completed"
        or qualification["trace_disposition"] != "consistent"
        or qualification["reconciliation"]
        != "reconciliations/reconciliation"
    ):
        raise SlurmQualificationLinuxError("qualification result is invalid")
    verified_reconciliation = reconciliation_verifier(
        package / qualification["reconciliation"]
    )
    if hasattr(verified_reconciliation, "report") and hasattr(
        verified_reconciliation, "result"
    ):
        artifacts = load_slurm_reconciliation_artifacts(
            run_id=qualification["run_id"],
            live_job_directories=(
                package / "raw" / "live-job",
                package / "normalized" / "live-job-normalized",
            ),
            live_step_directories=(
                package / "raw" / "live-step",
                package / "normalized" / "live-step-normalized",
            ),
            final_accounting_directories=(
                package / "raw" / "final-accounting",
                package / "normalized" / "final-accounting-normalized",
            ),
            final_job_directories=(
                package / "raw" / "final-job",
                package / "normalized" / "final-job-normalized",
            ),
        )
        if (
            artifacts.references != verified_reconciliation.report.input_references
            or reconcile_slurm_artifacts(
                artifacts,
                explicit_step_component=qualification["step_component"],
            )
            != verified_reconciliation.result
        ):
            raise SlurmQualificationLinuxError(
                "qualification source replay disagrees with reconciliation"
            )
    return SlurmQualificationResult(
        destination=package,
        job_id=qualification["job_id"],
        step_component=qualification["step_component"],
        terminal_state=qualification["terminal_state"],
        exit_code=qualification["exit_code"],
        manifest_sha256=hashlib.sha256(manifest).hexdigest(),
    )


def execute_slurm_channel_qualification(
    *,
    run_id: str,
    destination: Path,
    cluster_name: str,
    partition: str,
    target_node: str,
    python_path: Path,
    sbatch_path: Path,
    sacct_path: Path,
    scontrol_path: Path,
    scancel_path: Path,
    srun_path: Path,
    shell_path: Path,
    readiness_timeout_seconds: int = 120,
    completion_timeout_seconds: int = 300,
    command_timeout_seconds: int = 10,
    system: SlurmQualificationSystem | None = None,
    reconciliation_verifier: Callable[[Path], object] = verify_slurm_reconciliation,
    progress: Callable[[str], None] | None = None,
) -> SlurmQualificationResult:
    """Capture, reconcile, and atomically seal one production Slurm source."""

    operations = system or _ProductionSystem()
    if operations.geteuid() == 0:
        raise PermissionError("Slurm qualification must run as an ordinary user")
    run = _simple(run_id, "run_id")
    cluster = _simple(cluster_name, "cluster_name")
    queue = _simple(partition, "partition")
    node = _simple(target_node, "target_node")
    for value, field in (
        (readiness_timeout_seconds, "readiness_timeout_seconds"),
        (completion_timeout_seconds, "completion_timeout_seconds"),
        (command_timeout_seconds, "command_timeout_seconds"),
    ):
        if not isinstance(value, int) or isinstance(value, bool) or value < 1:
            raise ValueError(f"{field} must be positive")
    executables = {
        "python_path": _executable(python_path, "python_path"),
        "sbatch_path": _executable(sbatch_path, "sbatch_path"),
        "sacct_path": _executable(sacct_path, "sacct_path"),
        "scontrol_path": _executable(scontrol_path, "scontrol_path"),
        "scancel_path": _executable(scancel_path, "scancel_path"),
        "srun_path": _executable(srun_path, "srun_path"),
        "shell_path": _executable(shell_path, "shell_path"),
    }
    final = Path(destination)
    if (
        not final.is_absolute()
        or final.parent.is_symlink()
        or not final.parent.is_dir()
    ):
        raise ValueError("destination must have an existing absolute real parent")
    partial = final.with_name(final.name + ".partial")
    if final.exists() or final.is_symlink() or partial.exists() or partial.is_symlink():
        raise FileExistsError(final if final.exists() else partial)
    partial.mkdir(mode=0o700)
    os.chmod(partial, 0o700)
    raw_root = partial / "raw"
    normalized_root = partial / "normalized"
    reconciliation_root = partial / "reconciliations"
    for directory in (raw_root, normalized_root, reconciliation_root):
        directory.mkdir(mode=0o700)

    ready = partial / "step-ready.json"
    release = partial / "step-release"
    script = partial / "qualification.sbatch"
    _write_once(
        script,
        _batch_script(
            executables["srun_path"], executables["shell_path"], ready, release
        ),
        0o700,
    )
    job_id: int | None = None
    terminal_seen = False
    try:
        submission = _run_required(
            operations,
            (
                str(executables["sbatch_path"]),
                "--parsable",
                "--job-name=ambit-slurm-qualification",
                f"--partition={queue}",
                "--nodes=1",
                "--ntasks=1",
                "--cpus-per-task=1",
                f"--nodelist={node}",
                "--time=00:05:00",
                f"--output={partial / 'slurm.out'}",
                f"--error={partial / 'slurm.err'}",
                "--export=NIL",
                str(script),
            ),
            command_timeout_seconds,
            "job submission",
        )
        token = (
            submission.stdout.decode("ascii", errors="strict")
            .strip()
            .split(";", 1)[0]
        )
        if not token.isdigit() or int(token) < 1:
            raise SlurmQualificationLinuxError("job submission returned an invalid id")
        job_id = int(token)
        _notify(progress, f"submitted job_id={job_id}")
        step_component = _wait_ready(
            operations, ready, job_id, readiness_timeout_seconds
        )
        _notify(progress, f"step-ready job_id={job_id} step={step_component}")
        pairs = {
            "live-job": _capture(
                system=operations,
                python=executables["python_path"],
                raw_root=raw_root,
                normalized_root=normalized_root,
                run_id=run,
                kind="live-job",
                cluster_name=cluster,
                job_id=job_id,
                step_component=None,
                scontrol=executables["scontrol_path"],
                sacct=executables["sacct_path"],
                command_timeout_seconds=command_timeout_seconds,
            ),
            "live-step": _capture(
                system=operations,
                python=executables["python_path"],
                raw_root=raw_root,
                normalized_root=normalized_root,
                run_id=run,
                kind="live-step",
                cluster_name=cluster,
                job_id=job_id,
                step_component=step_component,
                scontrol=executables["scontrol_path"],
                sacct=executables["sacct_path"],
                command_timeout_seconds=command_timeout_seconds,
            ),
        }
        _notify(progress, "captured live-job and live-step")
        _write_once(release, b"release\n")
        _notify(progress, f"released job_id={job_id} step={step_component}")
        terminal_state, exit_code = _wait_terminal(
            operations,
            executables["sacct_path"],
            job_id,
            completion_timeout_seconds,
            command_timeout_seconds,
        )
        terminal_seen = True
        _notify(
            progress,
            f"terminal job_id={job_id} state={terminal_state} exit_code={exit_code}",
        )
        if terminal_state != "COMPLETED" or exit_code != "0:0":
            raise SlurmQualificationLinuxError(
                f"controlled job did not complete cleanly: {terminal_state} {exit_code}"
            )
        pairs["final-accounting"] = _capture(
            system=operations,
            python=executables["python_path"],
            raw_root=raw_root,
            normalized_root=normalized_root,
            run_id=run,
            kind="final-accounting",
            cluster_name=cluster,
            job_id=job_id,
            step_component=None,
            scontrol=executables["scontrol_path"],
            sacct=executables["sacct_path"],
            command_timeout_seconds=command_timeout_seconds,
        )
        pairs["final-job"] = _capture(
            system=operations,
            python=executables["python_path"],
            raw_root=raw_root,
            normalized_root=normalized_root,
            run_id=run,
            kind="final-job",
            cluster_name=cluster,
            job_id=job_id,
            step_component=None,
            scontrol=executables["scontrol_path"],
            sacct=executables["sacct_path"],
            command_timeout_seconds=command_timeout_seconds,
        )
        _notify(progress, "captured final-accounting and final-job")
        reconcile = (
            str(executables["python_path"]),
            "-m",
            "src.ambit.slurm_reconciliation_cli",
            "--output-root",
            str(reconciliation_root),
            "--reconciliation-id",
            "reconciliation",
            "--run-id",
            run,
            "--explicit-step-component",
            step_component,
        )
        for kind in ("live-job", "live-step", "final-accounting", "final-job"):
            reconcile += (f"--{kind}", *(str(path) for path in pairs[kind]))
        _run_required(
            operations,
            reconcile,
            command_timeout_seconds + 5,
            "Slurm reconciliation",
        )
        reconciliation = reconciliation_root / "reconciliation"
        reconciliation_verifier(reconciliation)
        _notify(progress, "reconciliation=pass")
        _write_once(
            partial / "qualification.json",
            _canonical(
                {
                    "schema_version": "ambit.slurm-channel-qualification/v0.1",
                    "run_id": run,
                    "cluster_name": cluster,
                    "job_id": job_id,
                    "step_component": step_component,
                    "terminal_state": terminal_state,
                    "exit_code": exit_code,
                    "task_disposition": "completed",
                    "trace_disposition": "consistent",
                    "reconciliation": "reconciliations/reconciliation",
                }
            ),
        )
        manifest, manifest_sha256 = _manifest(partial)
        _write_once(partial / "SHA256SUMS", manifest, 0o400)
        os.rename(partial, final)
        verified = verify_slurm_channel_qualification_package(
            final, reconciliation_verifier=reconciliation_verifier
        )
        if verified.manifest_sha256 != manifest_sha256:
            raise SlurmQualificationLinuxError(
                "qualification manifest changed after publication"
            )
        _notify(progress, "publication=pass")
        return verified
    except BaseException as exc:
        if job_id is not None and not terminal_seen:
            try:
                operations.run(
                    (str(executables["scancel_path"]), str(job_id)),
                    command_timeout_seconds,
                )
            except BaseException:
                pass
        try:
            _write_once(
                partial / "failure.json",
                _canonical(
                    {
                        "schema_version": (
                            "ambit.slurm-channel-qualification-failure/v0.1"
                        ),
                        "run_id": run,
                        "job_id": job_id,
                        "failure": str(exc).strip() or type(exc).__name__,
                    }
                ),
            )
        except BaseException:
            pass
        raise


__all__ = [
    "SlurmQualificationCommandResult",
    "SlurmQualificationLinuxError",
    "SlurmQualificationResult",
    "SlurmQualificationSystem",
    "execute_slurm_channel_qualification",
    "verify_slurm_channel_qualification_package",
]
