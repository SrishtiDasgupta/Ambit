"""White Lion calibration for paired executable-authority producers."""

from __future__ import annotations

import argparse
import errno
import hashlib
import json
import os
import re
import socket
import stat
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

from .schemas.trusted_executable_handoff import (
    TrustedExecutableHandleObservation,
    TrustedExecutableHandoffTerminal,
)
from .schemas.trusted_successful_exec import (
    TrustedSuccessfulExecObservation,
    TrustedSuccessfulExecTerminal,
)
from .storage.json_trusted_executable_handoff import (
    decode_trusted_executable_handoff_stream,
)
from .storage.json_trusted_successful_exec import (
    decode_trusted_successful_exec_stream,
)
from .trusted_executable_authority_runtime import (
    TrustedExecutableAuthorityRuntimeConfiguration,
    TrustedExecutableAuthorityRuntimeError,
    activate_trusted_executable_authority_runtime,
)
from .trusted_executable_authority_runtime_linux import (
    TrustedExecutableAuthorityLinuxSystem,
    TrustedExecutableAuthorityLinuxSystemConfiguration,
)


SCHEMA = "ambit.trusted-executable-authority-qualification/v0.1"
_RUN_ID = re.compile(r"^trusted-executable-authority-qualification-[0-9]{8}-[0-9]{3}$")
_UNIT = re.compile(r"^[A-Za-z0-9_.@-]+\.service$")
_DIGEST = re.compile(r"^[0-9a-f]{64}$")


class TrustedExecutableAuthorityQualificationError(RuntimeError):
    """Raised when a platform calibration cell is incomplete."""


def _canonical(value: object) -> bytes:
    return (json.dumps(value, allow_nan=False, separators=(",", ":"), sort_keys=True) + "\n").encode()


def _publish(path: Path, payload: bytes, mode: int = 0o400) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), mode)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())


def _stable_sha256(
    path: Path,
    trusted_uid: int | None = None,
    *,
    allow_empty: bool = False,
) -> str:
    descriptor = -1
    try:
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0))
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or (before.st_size < 1 and not allow_empty) or before.st_nlink != 1 or before.st_mode & (stat.S_IWGRP | stat.S_IWOTH) or (trusted_uid is not None and before.st_uid != trusted_uid):
            raise OSError("unsafe")
        digest = hashlib.sha256()
        for block in iter(lambda: os.read(descriptor, 1024 * 1024), b""):
            digest.update(block)
        after = os.fstat(descriptor)
    except OSError as exc:
        raise TrustedExecutableAuthorityQualificationError(f"input is unavailable or unsafe: {path}") from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity = lambda item: (item.st_dev, item.st_ino, item.st_mode, item.st_uid, item.st_nlink, item.st_size, item.st_mtime_ns, item.st_ctime_ns)
    if identity(before) != identity(after):
        raise TrustedExecutableAuthorityQualificationError(f"input changed while hashed: {path}")
    return digest.hexdigest()


def _identity(value: object) -> tuple[int, int, int, int, int]:
    return (value.device_major, value.device_minor, value.inode, value.file_size, value.ctime_ns)  # type: ignore[attr-defined]


def validate_qualification_capture(capture: Path, workload: dict[str, object], stress_count: int) -> dict[str, object]:
    """Validate live cell results and closed producer accounting."""

    handoff = decode_trusted_executable_handoff_stream((capture / "handoff.jsonl").read_bytes())
    successful = decode_trusted_successful_exec_stream((capture / "successful-exec.jsonl").read_bytes())
    handles = tuple(item for item in handoff[1:-1] if isinstance(item, TrustedExecutableHandleObservation))
    successes = tuple(item for item in successful[1:-1] if isinstance(item, TrustedSuccessfulExecObservation))
    handoff_terminal = handoff[-1]
    success_terminal = successful[-1]
    expected_successes = stress_count + 4
    if (
        workload.get("failed_exec_errno") != errno.ENOEXEC
        or workload.get("mount_exec") != "passed"
        or workload.get("nonleader_exec") != "passed"
        or workload.get("ordinary_exec") != "passed"
        or workload.get("stress_completed") != stress_count
        or not isinstance(handoff_terminal, TrustedExecutableHandoffTerminal)
        or not isinstance(success_terminal, TrustedSuccessfulExecTerminal)
        or len(successes) != expected_successes
        or len(handles) <= expected_successes
        or handoff_terminal.observations_written != len(handles)
        or success_terminal.observations_written != len(successes)
        or not any(item.old_pid != item.exec_pid for item in successes)
    ):
        raise TrustedExecutableAuthorityQualificationError("qualification cell counts disagree")
    handle_counts = Counter(_identity(item) for item in handles)
    success_counts = Counter(_identity(item) for item in successes)
    remainder = handle_counts - success_counts
    failed_identity = (
        workload.get("failed_executable_device_major"),
        workload.get("failed_executable_device_minor"),
        workload.get("failed_executable_inode"),
        workload.get("failed_executable_size"),
        workload.get("failed_executable_ctime_ns"),
    )
    failed_digest = workload.get("failed_executable_sha256")
    failed_handles = tuple(
        item
        for item in handles
        if _identity(item) == failed_identity
        and item.executable_sha256 == failed_digest
    )
    if (
        any(success_counts[key] > handle_counts[key] for key in success_counts)
        or len(failed_handles) != 1
        or remainder[failed_identity] != 1
        or max(success_counts.values(), default=0) < stress_count + 2
        or len({item.mount_id for item in handles}) < 2
    ):
        raise TrustedExecutableAuthorityQualificationError("permission and success multiplicity disagrees")
    digest_by_identity: dict[tuple[int, int, int, int, int], set[str]] = {}
    for item in handles:
        digest_by_identity.setdefault(_identity(item), set()).add(item.executable_sha256)
    if any(len(values) != 1 for values in digest_by_identity.values()):
        raise TrustedExecutableAuthorityQualificationError("one executable identity has ambiguous digests")
    return {
        "schema_version": SCHEMA,
        "cells": {
            "ambiguity_rejection": "pass",
            "failed_exec": "pass",
            "loss_accounting": "pass",
            "mount_coverage": "pass",
            "nonleader_exec": "pass",
            "successful_exec": "pass",
        },
        "handoff_observations": len(handles),
        "successful_exec_observations": len(successes),
        "failed_exec_observations": 1,
        "auxiliary_permission_observations": sum(remainder.values()) - 1,
        "verification": "pass",
    }


def _workload(arguments: argparse.Namespace) -> int:
    deadline = time.monotonic() + arguments.timeout_seconds
    while not arguments.gate.exists():
        if time.monotonic() >= deadline:
            raise TrustedExecutableAuthorityQualificationError("workload release timed out")
        time.sleep(0.02)
    ordinary = subprocess.run((str(arguments.success_executable),), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    if ordinary.returncode != 0:
        raise TrustedExecutableAuthorityQualificationError("ordinary exec cell failed")
    failed_errno = 0
    try:
        subprocess.run((str(arguments.failed_executable),), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    except OSError as exc:
        failed_errno = exc.errno or 0
    nonleader = subprocess.run((str(arguments.nonleader_workload), "nonleader-exec", str(arguments.success_executable)), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    if nonleader.returncode != 0:
        raise TrustedExecutableAuthorityQualificationError("nonleader exec cell failed")
    mounted = subprocess.run((str(arguments.mount_success_executable),), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    if mounted.returncode != 0:
        raise TrustedExecutableAuthorityQualificationError("watched-mount exec cell failed")
    completed = 0
    for _ in range(arguments.stress_count):
        result = subprocess.run((str(arguments.success_executable),), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        if result.returncode != 0:
            raise TrustedExecutableAuthorityQualificationError("stress exec cell failed")
        completed += 1
    failed_digest = _stable_sha256(arguments.failed_executable)
    failed_metadata = arguments.failed_executable.stat()
    _publish(arguments.result, _canonical({
        "failed_exec_errno": failed_errno,
        "failed_executable_ctime_ns": failed_metadata.st_ctime_ns,
        "failed_executable_device_major": os.major(failed_metadata.st_dev),
        "failed_executable_device_minor": os.minor(failed_metadata.st_dev),
        "failed_executable_inode": failed_metadata.st_ino,
        "failed_executable_sha256": failed_digest,
        "failed_executable_size": failed_metadata.st_size,
        "mount_exec": "passed",
        "nonleader_exec": "passed",
        "ordinary_exec": "passed",
        "stress_completed": completed,
    }))
    return 0


def _systemctl(*arguments: str) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(("/usr/bin/systemctl", *arguments), stdin=subprocess.DEVNULL, capture_output=True, check=False)


def _verify(arguments: argparse.Namespace) -> int:
    if _RUN_ID.fullmatch(arguments.run_id) is None or not arguments.input.is_absolute():
        raise TrustedExecutableAuthorityQualificationError("replay identity is invalid")
    metadata = arguments.input.lstat()
    if not stat.S_ISDIR(metadata.st_mode) or metadata.st_uid != arguments.trusted_uid or stat.S_IMODE(metadata.st_mode) != 0o700:
        raise TrustedExecutableAuthorityQualificationError("qualification package is unavailable or unsafe")
    manifest_path = arguments.input / "SHA256SUMS"
    _stable_sha256(manifest_path, arguments.trusted_uid)
    manifest = manifest_path.read_text(encoding="ascii").splitlines()
    expected_paths: list[Path] = []
    for line in manifest:
        parts = line.split("  ", 1)
        if len(parts) != 2 or _DIGEST.fullmatch(parts[0]) is None:
            raise TrustedExecutableAuthorityQualificationError("qualification manifest is invalid")
        relative = Path(parts[1])
        if relative.is_absolute() or not relative.parts or ".." in relative.parts or relative.as_posix() != parts[1]:
            raise TrustedExecutableAuthorityQualificationError("qualification manifest path is invalid")
        path = arguments.input / relative
        if _stable_sha256(path, arguments.trusted_uid, allow_empty=True) != parts[0]:
            raise TrustedExecutableAuthorityQualificationError("qualification manifest digest disagrees")
        expected_paths.append(path)
    actual_paths = sorted(path for path in arguments.input.rglob("*") if path.is_file() and path.name != "SHA256SUMS")
    if expected_paths != actual_paths:
        raise TrustedExecutableAuthorityQualificationError("qualification manifest coverage disagrees")
    qualification = json.loads((arguments.input / "qualification.json").read_text(encoding="utf-8"))
    workload = json.loads((arguments.input / "workload-result.json").read_text(encoding="utf-8"))
    replayed = validate_qualification_capture(arguments.input / "capture", workload, arguments.stress_count)
    if (
        qualification.get("schema_version") != SCHEMA
        or qualification.get("run_id") != arguments.run_id
        or any(qualification.get(name) != value for name, value in replayed.items())
    ):
        raise TrustedExecutableAuthorityQualificationError("qualification semantic replay disagrees")
    result = {
        "run_id": arguments.run_id,
        "cells": replayed["cells"],
        "verification": "pass",
    }
    print(json.dumps(result, separators=(",", ":"), sort_keys=True))
    return 0


def _run(arguments: argparse.Namespace) -> int:
    if os.geteuid() != 0 or _RUN_ID.fullmatch(arguments.run_id) is None or _UNIT.fullmatch(arguments.unit) is None:
        raise TrustedExecutableAuthorityQualificationError("qualification identity is invalid")
    declared = (
        ("qualifier", arguments.qualifier, arguments.qualifier_sha256),
        ("handoff", arguments.handoff, arguments.handoff_sha256),
        ("successful_exec", arguments.successful_exec, arguments.successful_exec_sha256),
        ("successful_exec_bpf", arguments.successful_exec_bpf, arguments.successful_exec_bpf_sha256),
        ("cgroup_probe", arguments.cgroup_probe, arguments.cgroup_probe_sha256),
        ("nonleader_workload", arguments.nonleader_workload, arguments.nonleader_workload_sha256),
        ("success_executable", arguments.success_executable, arguments.success_executable_sha256),
        ("mount_success_executable", arguments.mount_success_executable, arguments.mount_success_executable_sha256),
    )
    for _name, path, expected in declared:
        if not path.is_absolute() or _DIGEST.fullmatch(expected) is None or _stable_sha256(path) != expected:
            raise TrustedExecutableAuthorityQualificationError(f"input digest disagrees: {path}")
    if arguments.output.exists() or arguments.output.is_symlink():
        raise FileExistsError(arguments.output)
    arguments.output.mkdir(mode=0o700)
    failed = arguments.output / "failed-exec"
    _publish(failed, b"ambit-invalid-executable\n", 0o500)
    gate = arguments.output / "workload.release"
    workload_result = arguments.output / "workload-result.json"
    launch = subprocess.run(("/usr/bin/systemd-run", "--quiet", f"--unit={arguments.unit.removesuffix('.service')}", "--property=Type=exec", str(arguments.qualifier), "workload", "--gate", str(gate), "--result", str(workload_result), "--failed-executable", str(failed), "--success-executable", str(arguments.success_executable), "--mount-success-executable", str(arguments.mount_success_executable), "--nonleader-workload", str(arguments.nonleader_workload), "--stress-count", str(arguments.stress_count), "--timeout-seconds", str(arguments.timeout_seconds)), stdin=subprocess.DEVNULL, capture_output=True, check=False)
    if launch.returncode != 0:
        raise TrustedExecutableAuthorityQualificationError("cannot start transient workload")
    control_group = ""
    deadline = time.monotonic() + arguments.timeout_seconds
    while time.monotonic() < deadline:
        shown = _systemctl("show", "--property=ControlGroup", "--value", arguments.unit)
        if shown.returncode == 0:
            control_group = shown.stdout.decode("ascii").strip()
            if control_group.startswith("/") and control_group != "/":
                break
        time.sleep(0.05)
    else:
        raise TrustedExecutableAuthorityQualificationError("transient workload cgroup is unavailable")
    cgroup = Path("/sys/fs/cgroup") / control_group.removeprefix("/")
    boot_id = Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip()
    system = TrustedExecutableAuthorityLinuxSystem(TrustedExecutableAuthorityLinuxSystemConfiguration(cgroup_probe=arguments.cgroup_probe))
    cgroup_id = system.cgroup_id(cgroup)
    configuration = TrustedExecutableAuthorityRuntimeConfiguration(run_id=arguments.run_id, output_directory=arguments.output / "capture", source_host=socket.gethostname(), boot_id=boot_id, target_cgroup=cgroup, target_cgroup_id=cgroup_id, handoff_collector=arguments.handoff, successful_exec_collector=arguments.successful_exec, successful_exec_bpf=arguments.successful_exec_bpf, watched_mounts=tuple(arguments.watch_mount), trust_domain=arguments.trust_domain, readiness_timeout_seconds=arguments.timeout_seconds, stop_timeout_seconds=arguments.timeout_seconds)
    session = activate_trusted_executable_authority_runtime(configuration, system=system)
    try:
        _publish(gate, b"release\n")
        while not workload_result.exists():
            if time.monotonic() >= deadline:
                raise TrustedExecutableAuthorityQualificationError("controlled workload timed out")
            time.sleep(0.05)
        workload = json.loads(workload_result.read_text(encoding="utf-8"))
        runtime = session.stop()
    except Exception:
        if session.is_active:
            session.abort("qualification-workload-failed")
        raise
    result = validate_qualification_capture(runtime.output_directory, workload, arguments.stress_count)
    result.update({"run_id": arguments.run_id, "node": socket.gethostname(), "capture_manifest_sha256": runtime.manifest_sha256, "input_sha256s": {name: digest for name, _path, digest in declared}, "orchestration_sha256s": {"launcher": arguments.launcher_sha256, "playbook": arguments.playbook_sha256}})
    _publish(arguments.output / "qualification.json", _canonical(result))
    files = sorted(path for path in arguments.output.rglob("*") if path.is_file())
    manifest = b"".join(f"{_stable_sha256(path, allow_empty=True)}  {path.relative_to(arguments.output).as_posix()}\n".encode() for path in files)
    _publish(arguments.output / "SHA256SUMS", manifest)
    print(json.dumps(result, separators=(",", ":"), sort_keys=True))
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ambit-trusted-executable-authority-qualification-v01")
    commands = parser.add_subparsers(dest="command", required=True)
    workload = commands.add_parser("workload")
    for name in ("gate", "result", "failed_executable", "success_executable", "mount_success_executable", "nonleader_workload"):
        workload.add_argument(f"--{name.replace('_', '-')}", type=Path, required=True)
    workload.add_argument("--stress-count", type=int, required=True)
    workload.add_argument("--timeout-seconds", type=int, required=True)
    verify = commands.add_parser("verify")
    verify.add_argument("--input", type=Path, required=True)
    verify.add_argument("--run-id", required=True)
    verify.add_argument("--trusted-uid", type=int, required=True)
    verify.add_argument("--stress-count", type=int, default=128)
    run = commands.add_parser("run")
    run.add_argument("--run-id", required=True)
    run.add_argument("--unit", required=True)
    run.add_argument("--output", type=Path, required=True)
    run.add_argument("--qualifier", type=Path, required=True)
    run.add_argument("--qualifier-sha256", required=True)
    for name in ("handoff", "successful_exec", "successful_exec_bpf", "cgroup_probe", "nonleader_workload"):
        run.add_argument(f"--{name.replace('_', '-')}", type=Path, required=True)
        run.add_argument(f"--{name.replace('_', '-')}-sha256", required=True)
    run.add_argument("--success-executable", type=Path, default=Path("/usr/bin/true"))
    run.add_argument("--success-executable-sha256", required=True)
    run.add_argument("--mount-success-executable", type=Path, required=True)
    run.add_argument("--mount-success-executable-sha256", required=True)
    run.add_argument("--watch-mount", type=Path, action="append", required=True)
    run.add_argument("--trust-domain", default="white-lion-production")
    run.add_argument("--launcher-sha256", required=True)
    run.add_argument("--playbook-sha256", required=True)
    run.add_argument("--stress-count", type=int, default=128)
    run.add_argument("--timeout-seconds", type=int, default=120)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.command == "workload":
            return _workload(arguments)
        if arguments.command == "verify":
            return _verify(arguments)
        return _run(arguments)
    except (OSError, ValueError, subprocess.SubprocessError, TrustedExecutableAuthorityRuntimeError, TrustedExecutableAuthorityQualificationError) as exc:
        print(f"ambit-trusted-executable-authority-qualification-v01: {exc}", file=sys.stderr)
        return 65


if __name__ == "__main__":
    raise SystemExit(main())
