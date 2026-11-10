"""Trusted, descriptor-bound controller launch with pre-tool enrollment."""

from __future__ import annotations

import hashlib
import json
import os
import re
import signal
import socket
import stat
import subprocess
import sys
import threading
import time
from pathlib import Path, PurePosixPath

from .controller_capture import ControllerCaptureStore, _canonical
from .controller_capture_linux import observe_controller_process, _file_identity
from .controller_capture_transport import peer_identity, receive_line
from .production_native_run_evidence import _file


_FIELDS = {"schema_version", "run_id", "argv", "environment", "cwd", "gid", "cgroup_directory",
           "output_directory", "executable_sha256", "capture_socket", "timeout_seconds"}
_RESERVED = {"AMBIT_CONTROLLER_CAPTURE_SOCKET", "AMBIT_RUN_ID"}
_BOOTSTRAP = ("import runpy, sys; sys.path.insert(0, sys.argv.pop(1)); "
              "runpy.run_module('src.ambit.controller_capture_gate', run_name='__main__')")


def _absolute(value: object) -> bool:
    return (isinstance(value, str) and "\0" not in value and PurePosixPath(value).is_absolute()
            and PurePosixPath(value).as_posix() == value and ".." not in PurePosixPath(value).parts)


def decode_controller_launch_plan(payload: bytes) -> dict[str, object]:
    value = json.loads(payload)
    if (not isinstance(value, dict) or set(value) != _FIELDS or _canonical(value) != payload
            or value["schema_version"] != "ambit.controller-launch-plan/v0.1"
            or not isinstance(value["run_id"], str) or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", value["run_id"]) is None
            or not isinstance(value["argv"], list) or not value["argv"] or not _absolute(value["argv"][0])
            or any(not isinstance(item, str) or not item or "\0" in item for item in value["argv"])
            or type(value["gid"]) is not int or value["gid"] < 1
            or type(value["timeout_seconds"]) is not int or not 1 <= value["timeout_seconds"] <= 604800
            or any(not _absolute(value[field]) for field in ("cwd", "cgroup_directory", "output_directory", "capture_socket"))
            or not str(value["cgroup_directory"]).startswith("/sys/fs/cgroup/")
            or not isinstance(value["environment"], dict)
            or any(not isinstance(key, str) or re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key) is None
                   or key in _RESERVED or not isinstance(item, str) or "\0" in item
                   for key, item in value["environment"].items())
            or not isinstance(value["executable_sha256"], str)
            or re.fullmatch(r"[0-9a-f]{64}", value["executable_sha256"]) is None
            or len(payload) > 60000):
        raise ValueError("controller launch plan is invalid")
    return value


def _executable_descriptor(path: Path, expected: str) -> int:
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        before = os.fstat(descriptor)
        if (not stat.S_ISREG(before.st_mode) or before.st_uid != 0
                or before.st_mode & (stat.S_IWGRP | stat.S_IWOTH | stat.S_ISUID | stat.S_ISGID)
                or not before.st_mode & stat.S_IXUSR or os.read(descriptor, 4) != b"\x7fELF"):
            raise ValueError("controller executable must be a trusted regular ELF file")
        os.lseek(descriptor, 0, os.SEEK_SET)
        digest = hashlib.sha256()
        while block := os.read(descriptor, 1024 * 1024):
            digest.update(block)
        if digest.hexdigest() != expected or _file_identity(before) != _file_identity(os.fstat(descriptor)):
            raise ValueError("controller executable digest changed or disagrees")
        os.lseek(descriptor, 0, os.SEEK_SET)
        return descriptor
    except BaseException:
        os.close(descriptor)
        raise


def launch_controller(*, store: ControllerCaptureStore, launch_plan: Path,
                       launch_plan_sha256: str, runtime: Path,
                       stop_event: threading.Event | None = None) -> dict[str, object]:
    """Launch as the frozen UID, enroll the blocked lifetime, then release exec.

    This captures enrollment and proposals only. It does not assert that all
    controller sensor families are active or that state is corroborated.
    """
    if os.geteuid() != 0 or sys.platform != "linux":
        raise ValueError("trusted controller launch requires Linux root")
    payload = store._read(launch_plan)
    if hashlib.sha256(payload).hexdigest() != launch_plan_sha256:
        raise ValueError("controller launch plan digest disagrees")
    profile = decode_controller_launch_plan(payload)
    run = store.registry.load(profile["run_id"])
    if store._root(run.run_id).exists():
        raise ValueError("controller is already enrolled; automatic relaunch is unsupported")
    if run.execution_uid < 1:
        raise ValueError("controller execution UID is invalid")
    capture_socket = Path(profile["capture_socket"])
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.settimeout(5)
        connection.connect(str(capture_socket))
        if peer_identity(connection)[1] != 0:
            raise ValueError("controller capture service is not root-authenticated")
        connection.sendall(_canonical({"schema_version": "ambit.controller-capture-request/v0.1", "action": "probe"}))
        ready = json.loads(receive_line(connection))
        if (ready.get("disposition") != "capture-receiver-ready" or ready.get("verification") != "pass"
                or ready.get("collector_runtime_sha256") != store.runtime_sha256):
            raise ValueError("controller capture receiver runtime disagrees")
    cgroup = Path(profile["cgroup_directory"])
    for directory in (cgroup, *cgroup.parents):
        metadata = directory.lstat()
        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode) or metadata.st_uid != 0 or metadata.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
            raise ValueError("trusted controller cgroup boundary is unsafe")
        if directory == Path("/sys/fs/cgroup"):
            break
    if (cgroup / "cgroup.procs").read_text().strip():
        raise ValueError("controller cgroup must be empty before launch")
    output = Path(profile["output_directory"])
    store._directory(output.parent)
    output.mkdir(mode=0o700)
    executable = _executable_descriptor(Path(profile["argv"][0]), profile["executable_sha256"])
    release_read, release_write = os.pipe()
    child: subprocess.Popen[bytes] | None = None
    try:
        with (output / "stdout.raw").open("xb") as stdout, (output / "stderr.raw").open("xb") as stderr:
            os.chmod(output / "stdout.raw", 0o600)
            os.chmod(output / "stderr.raw", 0o600)
            child = subprocess.Popen(
                [sys.executable, "-I", "-S", "-c", _BOOTSTRAP, str(runtime),
                 "--release-fd", str(release_read), "--executable-fd", str(executable), "--parent-pid", str(os.getpid())],
                stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr, cwd="/",
                env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}, pass_fds=(release_read, executable),
                user=run.execution_uid, group=profile["gid"], extra_groups=[], start_new_session=True,
            )
            os.close(release_read)
            release_read = -1
            with (cgroup / "cgroup.procs").open("w") as stream:
                stream.write(str(child.pid) + "\n")
            members = (cgroup / "cgroup.procs").read_text().split()
            if members != [str(child.pid)]:
                raise ValueError("controller cgroup membership disagrees before release")
            observed = observe_controller_process(pid=child.pid)
            if observed.cgroup_id != cgroup.stat().st_ino:
                raise ValueError("controller enrollment cgroup identity disagrees")
            store.enroll(run_id=run.run_id, subject=observed, requester_uid=0, launch_plan_sha256=launch_plan_sha256)
            environment = {**profile["environment"], "AMBIT_RUN_ID": run.run_id,
                           "AMBIT_CONTROLLER_CAPTURE_SOCKET": str(capture_socket)}
            frame = _canonical({"schema_version": "ambit.controller-release/v0.1", "argv": profile["argv"],
                                "environment": environment, "cwd": profile["cwd"]})
            with os.fdopen(release_write, "wb") as release:
                release_write = -1
                release.write(frame)
                release.flush()
            deadline = time.monotonic() + profile["timeout_seconds"]
            while True:
                if stop_event is not None and stop_event.is_set():
                    raise ValueError("controller launch interrupted; capture prefix retained")
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise ValueError("controller launch timed out; capture prefix retained")
                try:
                    returncode = child.wait(timeout=min(1, remaining))
                    break
                except subprocess.TimeoutExpired:
                    continue
            stdout.flush()
            stderr.flush()
            os.fsync(stdout.fileno())
            os.fsync(stderr.fileno())
        for path in output.iterdir():
            path.chmod(0o400)
        try:
            capture = store.verify(run.run_id)
        except (OSError, ValueError):
            capture = {"workflow_state": "incomplete-controller-capture"}
        report = {"schema_version": "ambit.controller-launch-result/v0.1", "run_id": run.run_id,
                  "pid": child.pid, "process_returncode": returncode, "launch_plan_sha256": launch_plan_sha256,
                  "controller_capture": capture, "capture_scope": "enrollment-and-stage-proposals-only",
                  "full_workflow_qualified": False}
        store._write(output / "launch-result.json", _canonical(report))
        manifest = b"".join(f"{_file(output / name)}  {name}\n".encode()
                             for name in ("launch-result.json", "stderr.raw", "stdout.raw"))
        store._write(output / "SHA256SUMS", manifest)
        store._sync_directories(output, output.parent)
        return {"schema_version": "ambit.controller-launch-receipt/v0.1", "launch_result": report,
                "output_directory": str(output), "manifest_sha256": hashlib.sha256(manifest).hexdigest(),
                "full_workflow_qualified": False}
    finally:
        for descriptor in (release_read, release_write, executable):
            if descriptor >= 0:
                os.close(descriptor)
        if child is not None and child.poll() is None:
            os.killpg(child.pid, signal.SIGTERM)
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(child.pid, signal.SIGKILL)
                child.wait()
