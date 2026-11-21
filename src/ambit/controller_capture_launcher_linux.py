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
from contextlib import nullcontext
from pathlib import Path, PurePosixPath

from .controller_capture import ControllerCaptureStore, _canonical
from .controller_capture_linux import observe_controller_process, _file_identity
from .controller_capture_transport import peer_identity, receive_line
from .controller_process_capture import activate_controller_process_capture, ControllerProcessCaptureSession
from .controller_filesystem_capture import activate_controller_filesystem_capture, ControllerFilesystemCaptureSession
from .controller_passive_executable_capture import (
    activate_controller_passive_executable_capture as activate_controller_executable_capture,
    ControllerPassiveExecutableCaptureSession as ControllerExecutableCaptureSession,
)
from .controller_network_capture import activate_controller_network_capture, ControllerNetworkCaptureSession
from .controller_runtime_context import capture_controller_runtime_context
from .controller_credential_lifecycle import (
    initialize_controller_credentials, require_controller_credentials_live, finalize_controller_credentials,
    ControllerCredentialLifecycleIncompleteError,
)
from .host_clock import HostClockSource, read_host_clock_ns
from .production_native_run_evidence import _file
from .controller_workload_lifecycle import observe, record_observation_failure, wait_for_released_controller
from .observation_delivery import emit_observation_delivery


_FIELDS = {"schema_version", "run_id", "argv", "environment", "cwd", "gid", "cgroup_directory",
           "output_directory", "executable_sha256", "capture_socket", "timeout_seconds",
           "process_capture_profile", "process_capture_profile_sha256"}
_RESERVED = {"AMBIT_CONTROLLER_CAPTURE_SOCKET", "AMBIT_RUN_ID"}
_FILESYSTEM_FIELDS = {"filesystem_capture_profile", "filesystem_capture_profile_sha256"}
_EXECUTABLE_FIELDS = {"executable_capture_profile", "executable_capture_profile_sha256"}
_NETWORK_FIELDS = {"network_capture_profile", "network_capture_profile_sha256"}
_CREDENTIAL_FIELDS = {"credential_classification", "credential_classification_sha256"}
_CONTROLLER_CGROUP_ROOT = Path("/sys/fs/cgroup")
_BOOTSTRAP = ("import runpy, sys; sys.path.insert(0, sys.argv.pop(1)); "
              "runpy.run_module('src.ambit.controller_capture_gate', run_name='__main__')")


def _absolute(value: object) -> bool:
    return (isinstance(value, str) and "\0" not in value and PurePosixPath(value).is_absolute()
            and PurePosixPath(value).as_posix() == value and ".." not in PurePosixPath(value).parts)


def decode_controller_launch_plan(payload: bytes) -> dict[str, object]:
    value = json.loads(payload)
    if not isinstance(value, dict):
        raise ValueError("controller launch plan is invalid")
    credential = value.get("schema_version") == "ambit.controller-launch-plan/v0.6"
    network = credential or value.get("schema_version") == "ambit.controller-launch-plan/v0.5"
    executable = network or value.get("schema_version") == "ambit.controller-launch-plan/v0.4"
    filesystem = executable or value.get("schema_version") == "ambit.controller-launch-plan/v0.3"
    fields = _FIELDS | (_FILESYSTEM_FIELDS if filesystem else set()) | (_EXECUTABLE_FIELDS if executable else set()) | (_NETWORK_FIELDS if network else set()) | (_CREDENTIAL_FIELDS if credential else set())
    if (set(value) != fields or _canonical(value) != payload
            or value["schema_version"] not in ("ambit.controller-launch-plan/v0.2", "ambit.controller-launch-plan/v0.3", "ambit.controller-launch-plan/v0.4", "ambit.controller-launch-plan/v0.5", "ambit.controller-launch-plan/v0.6")
            or not isinstance(value["run_id"], str) or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", value["run_id"]) is None
            or not isinstance(value["argv"], list) or not value["argv"] or not _absolute(value["argv"][0])
            or any(not isinstance(item, str) or not item or "\0" in item for item in value["argv"])
            or type(value["gid"]) is not int or value["gid"] < 1
            or type(value["timeout_seconds"]) is not int or not 1 <= value["timeout_seconds"] <= 604800
            or any(not _absolute(value[field]) for field in ("cwd", "cgroup_directory", "output_directory", "capture_socket", "process_capture_profile"))
            or not Path(value["cgroup_directory"]).is_relative_to(_CONTROLLER_CGROUP_ROOT)
            or Path(value["cgroup_directory"]) == _CONTROLLER_CGROUP_ROOT
            or not isinstance(value["environment"], dict)
            or any(not isinstance(key, str) or re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key) is None
                   or key in _RESERVED or not isinstance(item, str) or "\0" in item
                   for key, item in value["environment"].items())
            or not isinstance(value["executable_sha256"], str)
            or re.fullmatch(r"[0-9a-f]{64}", value["executable_sha256"]) is None
            or not isinstance(value["process_capture_profile_sha256"], str)
            or re.fullmatch(r"[0-9a-f]{64}", value["process_capture_profile_sha256"]) is None
            or (filesystem and (not _absolute(value["filesystem_capture_profile"])
                or not isinstance(value["filesystem_capture_profile_sha256"], str)
                or re.fullmatch(r"[0-9a-f]{64}", value["filesystem_capture_profile_sha256"]) is None))
            or (executable and (not _absolute(value["executable_capture_profile"])
                or not isinstance(value["executable_capture_profile_sha256"], str)
                or re.fullmatch(r"[0-9a-f]{64}", value["executable_capture_profile_sha256"]) is None))
            or (network and (not _absolute(value['network_capture_profile'])
                or not isinstance(value['network_capture_profile_sha256'], str)
                or re.fullmatch(r'[0-9a-f]{64}', value['network_capture_profile_sha256']) is None))
            or (credential and (not _absolute(value["credential_classification"])
                or not isinstance(value["credential_classification_sha256"], str)
                or re.fullmatch(r"[0-9a-f]{64}", value["credential_classification_sha256"]) is None))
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


def _probe_receiver(capture_socket: Path, runtime_sha256: str | None) -> None:
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.settimeout(5)
        connection.connect(str(capture_socket))
        if peer_identity(connection)[1] != 0:
            raise ValueError("controller capture service is not root-authenticated")
        connection.sendall(_canonical({"schema_version": "ambit.controller-capture-request/v0.1", "action": "probe"}))
        ready = json.loads(receive_line(connection))
        if (ready.get("disposition") != "capture-receiver-ready" or ready.get("verification") != "pass"
                or ready.get("collector_runtime_sha256") != runtime_sha256):
            raise ValueError("controller capture receiver runtime disagrees")


def _controller_cgroup(profile: dict[str, object]) -> Path:
    cgroup = Path(profile["cgroup_directory"])
    for directory in (cgroup, *cgroup.parents):
        metadata = directory.lstat()
        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode) or metadata.st_uid != 0 or metadata.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
            raise ValueError("trusted controller cgroup boundary is unsafe")
        if directory == _CONTROLLER_CGROUP_ROOT:
            break
    if (cgroup / "cgroup.procs").read_text().strip():
        raise ValueError("controller cgroup must be empty before launch")
    for name in ("cgroup.kill", "cgroup.events"):
        metadata = (cgroup / name).lstat()
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_uid != 0:
            raise ValueError("controller cgroup lacks trusted subtree termination support")
    if _controller_scope_populated(cgroup):
        raise ValueError("controller cgroup subtree must be empty before launch")
    return cgroup


def _controller_scope_populated(cgroup: Path) -> bool:
    values = [line.split()[1:] for line in (cgroup / "cgroup.events").read_text(encoding="ascii").splitlines()
              if line.split()[:1] == ["populated"]]
    if len(values) != 1 or values[0] not in (["0"], ["1"]):
        raise ValueError("controller cgroup population evidence is invalid")
    return values[0] == ["1"]


def _wait_controller_scope_empty(cgroup: Path, expected_id: int, timeout_seconds: int = 5) -> None:
    deadline = time.monotonic() + timeout_seconds
    while True:
        if cgroup.stat().st_ino != expected_id:
            raise ValueError("controller cgroup identity changed during drain")
        if not _controller_scope_populated(cgroup):
            return
        if time.monotonic() >= deadline:
            raise ValueError("controller descendants remain; process capture cannot be finalized")
        time.sleep(0.05)


def _terminate_controller_scope(cgroup: Path, expected_id: int) -> None:
    if cgroup.stat().st_ino != expected_id:
        raise ValueError("controller cgroup identity changed before termination")
    with (cgroup / "cgroup.kill").open("w") as stream:
        stream.write("1\n")
    _wait_controller_scope_empty(cgroup, expected_id)


def _stop_owned_workload(child: subprocess.Popen, cgroup: Path, expected_id: int) -> None:
    """Execution-policy cleanup, never a sensor-health callback."""
    if child.poll() is None:
        os.killpg(child.pid, signal.SIGTERM)
        try:
            child.wait(timeout=5)
        except subprocess.TimeoutExpired:
            os.killpg(child.pid, signal.SIGKILL)
            child.wait(timeout=5)
    if cgroup.stat().st_ino != expected_id:
        raise ValueError('controller cgroup identity changed before cleanup')
    if _controller_scope_populated(cgroup):
        _terminate_controller_scope(cgroup, expected_id)


def _abort_collectors(sessions: dict, failures: dict) -> None:
    for source in ('network', 'executable', 'filesystem', 'process'):
        session = sessions.get(source)
        if session is not None:
            def abort(session=session):
                if session.is_active:
                    session.abort('controller capture incomplete; workload lifecycle preserved')
            observe(failures, source, 'cleanup', abort)


def _incomplete_launch(store: ControllerCaptureStore, output: Path, report: dict, failures: dict) -> dict:
    """Return the actual outcome even when evidence cannot be written or sealed."""
    marker = output / 'SHA256SUMS'
    if observe(failures, 'publication', 'inspect', marker.exists):
        # This is a newly failed derived publication, not a previously sealed raw
        # source. Preserve its bytes under a name complete-package readers reject.
        def quarantine():
            destination = output / 'publication-manifest.incomplete'
            if destination.exists():
                raise ValueError('publication prefix already exists')
            marker.rename(destination)
        observe(failures, 'publication', 'quarantine', quarantine)
    report.update(schema_version='ambit.controller-launch-incomplete/v0.1',
                  observation_complete=False, observation_failures=failures,
                  capture_publication_complete=False, full_workflow_qualified=False)
    def write_diagnostic():
        store._write(output / 'launch-diagnostic.json', _canonical(report))
        return True
    written = observe(failures, 'publication', 'diagnostic', write_diagnostic)
    if written is not True:
        emit_observation_delivery(report)
    return {'schema_version': 'ambit.controller-launch-incomplete-receipt/v0.1',
            'launch_result': report, 'output_directory': str(output),
            'manifest_sha256': None, 'diagnostic_published': written is True,
            'full_workflow_qualified': False}


def launch_controller(*, store: ControllerCaptureStore, launch_plan: Path,
                       launch_plan_sha256: str, runtime: Path,
                       stop_event: threading.Event | None = None,
                       proposal_lock: threading.Lock | None = None) -> dict[str, object]:
    """Arm process, filesystem, passive-exec and network sources before release.

    Released workload lifetime is independent of observer health/finalization.
    Other controller sensor families and corroborated workflow state remain
    separate gates. A clean process channel is not complete workflow coverage.
    """
    if os.geteuid() != 0 or sys.platform != "linux":
        raise ValueError("trusted controller launch requires Linux root")
    payload = store._read(launch_plan)
    if hashlib.sha256(payload).hexdigest() != launch_plan_sha256:
        raise ValueError("controller launch plan digest disagrees")
    profile = decode_controller_launch_plan(payload)
    if profile["schema_version"] != "ambit.controller-launch-plan/v0.6":
        raise ValueError("new live controller launch requires process and filesystem and executable and network capture profiles and credential classification")
    run = store.registry.load(profile["run_id"])
    if store._root(run.run_id).exists():
        raise ValueError("controller is already enrolled; automatic relaunch is unsupported")
    if run.execution_uid < 1:
        raise ValueError("controller execution UID is invalid")
    capture_socket = Path(profile["capture_socket"])
    _probe_receiver(capture_socket, store.runtime_sha256)
    cgroup = _controller_cgroup(profile)
    owned_cgroup_id = cgroup.stat().st_ino
    output = Path(profile["output_directory"])
    store._directory(output.parent)
    output.mkdir(mode=0o700)
    credential_arguments = dict(store=store, launch_plan=launch_plan, launch_plan_sha256=launch_plan_sha256)
    executable = -1
    release_read, release_write = -1, -1
    child: subprocess.Popen[bytes] | None = None
    process_capture: ControllerProcessCaptureSession | None = None
    filesystem_capture: ControllerFilesystemCaptureSession | None = None
    executable_capture: ControllerExecutableCaptureSession | None = None
    network_capture: ControllerNetworkCaptureSession | None = None
    failures: dict = {}
    released = False
    deadline = None
    workload = None
    runtime_context = None

    def sessions():
        return {'process': process_capture, 'filesystem': filesystem_capture,
                'executable': executable_capture, 'network': network_capture}

    def scope_empty():
        if cgroup.stat().st_ino != owned_cgroup_id:
            raise ValueError('controller cgroup identity changed while waiting')
        return not _controller_scope_populated(cgroup)

    def wait_for_workload(checks):
        return wait_for_released_controller(child, deadline=deadline, stop_event=stop_event,
            checks=checks, scope_empty=scope_empty,
            stop_workload=lambda: _stop_owned_workload(child, cgroup, owned_cgroup_id), failures=failures)

    try:
        initialize_controller_credentials(**credential_arguments)
        executable = _executable_descriptor(Path(profile["argv"][0]), profile["executable_sha256"])
        release_read, release_write = os.pipe()
        process_capture = activate_controller_process_capture(
            store=store, run_id=run.run_id, profile_path=Path(profile["process_capture_profile"]),
            launch_plan_path=launch_plan, launch_plan_sha256=launch_plan_sha256,
            profile_sha256=profile["process_capture_profile_sha256"], target_cgroup=cgroup,
            target_cgroup_id=owned_cgroup_id, output_directory=output / "process-capture",
        )
        process_capture.require_live()
        filesystem_capture = activate_controller_filesystem_capture(
            store=store, run_id=run.run_id, profile_path=Path(profile["filesystem_capture_profile"]),
            profile_sha256=profile["filesystem_capture_profile_sha256"], launch_plan_path=launch_plan,
            launch_plan_sha256=launch_plan_sha256, target_cgroup=cgroup,
            target_cgroup_id=owned_cgroup_id, output_directory=output / "filesystem-capture",
        )
        filesystem_capture.require_live()
        executable_capture = activate_controller_executable_capture(
            store=store, run_id=run.run_id, profile_path=Path(profile["executable_capture_profile"]),
            profile_sha256=profile["executable_capture_profile_sha256"], launch_plan_path=launch_plan,
            launch_plan_sha256=launch_plan_sha256, target_cgroup=cgroup,
            target_cgroup_id=owned_cgroup_id, output_directory=output / "executable-capture",
        )
        executable_capture.require_live()
        network_capture = activate_controller_network_capture(
            store=store, run_id=run.run_id, profile_path=Path(profile['network_capture_profile']),
            profile_sha256=profile['network_capture_profile_sha256'], launch_plan_path=launch_plan,
            launch_plan_sha256=launch_plan_sha256, target_cgroup=cgroup,
            target_cgroup_id=owned_cgroup_id, output_directory=output / 'network-capture')
        network_capture.require_live()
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
            if observed.cgroup_id != owned_cgroup_id or cgroup.stat().st_ino != owned_cgroup_id:
                raise ValueError("controller enrollment cgroup identity disagrees")
            store.enroll(run_id=run.run_id, subject=observed, requester_uid=0, launch_plan_sha256=launch_plan_sha256)
            filesystem_capture.require_enrollment()
            executable_capture.require_enrollment()
            network_capture.require_enrollment()
            runtime_context = capture_controller_runtime_context(store=store, run_id=run.run_id,
                destination=output / 'runtime-context', runtime_sha256=store.runtime_sha256)
            environment = {**profile["environment"], "AMBIT_RUN_ID": run.run_id,
                           "AMBIT_CONTROLLER_CAPTURE_SOCKET": str(capture_socket)}
            frame = _canonical({"schema_version": "ambit.controller-release/v0.1", "argv": profile["argv"],
                                "environment": environment, "cwd": profile["cwd"]})
            with os.fdopen(release_write, "wb") as release:
                release_write = -1
                # Once release is attempted, a write/close failure does not prove
                # the child stayed held. Wait its actual outcome under the same
                # deadline rather than killing it because evidence setup failed.
                deadline = time.monotonic() + profile['timeout_seconds']
                released = True
                release.write(frame)
                release.flush()
            checks = {source: session.require_live for source, session in sessions().items()}
            checks['credentials'] = lambda: require_controller_credentials_live(**credential_arguments)
            workload = wait_for_workload(checks)
            for name, stream in (('stdout', stdout), ('stderr', stderr)):
                observe(failures, name, 'flush', stream.flush)
                observe(failures, name, 'sync', lambda stream=stream: os.fsync(stream.fileno()))
    except (KeyboardInterrupt, SystemExit):
        if not released:
            raise
        # An explicit interruption is an execution-policy request, not a sensor
        # failure. It still uses the owned-workload stop operation.
        stop_event = threading.Event()
        stop_event.set()
        workload = wait_for_workload({})
    except Exception as exc:
        if not released:
            raise
        record_observation_failure(failures, 'launcher', 'after-release', exc)
    finally:
        for descriptor in (release_read, release_write, executable):
            if descriptor >= 0:
                observe(failures, 'launcher', 'close-descriptor', lambda descriptor=descriptor: os.close(descriptor))
        if not released:
            if child is not None:
                observe(failures, 'workload', 'setup-cleanup',
                        lambda: _stop_owned_workload(child, cgroup, owned_cgroup_id))
            _abort_collectors(sessions(), failures)
            if failures:
                emit_observation_delivery({'run_id': run.run_id, 'workload_released': False,
                                           'cleanup_failures': failures})
        elif workload is None:
            # Unexpected post-release output/metadata errors do not authorize a
            # workload kill. Preserve the original execution deadline.
            workload = wait_for_workload({})

    finished = observe(failures, 'clock', 'finish', lambda: read_host_clock_ns(HostClockSource.BOOTTIME))
    if finished is not None and workload['process_returncode'] is not None:
        task_exit = {'schema_version': 'ambit.controller-observed-task-exit/v0.1',
            'run_id': run.run_id, 'source_host': observed.source_host, 'boot_id': observed.boot_id,
            'clock_domain_id': 'linux-boottime:' + observed.boot_id,
            'controller_process_identity': observed.process_identity,
            'pid': child.pid, 'process_returncode': workload['process_returncode'],
            'controller_finished_boottime_ns': finished, 'target_cgroup_id': owned_cgroup_id}
        # Closing proposal admission shares the receiver's lock. The controller
        # has already exited, and a snapshot in progress can finish or record loss.
        with proposal_lock if proposal_lock is not None else nullcontext():
            observe(failures, 'task-exit', 'write', lambda: store._write(output / 'task-exit.json', _canonical(task_exit)))

    receipts = {}
    if finished is not None and workload['scope_empty'] is True:
        for source in ('network', 'filesystem', 'process', 'executable'):
            def finalize(source=source):
                receipt = sessions()[source].stop(controller_finished_boottime_ns=finished)
                if not isinstance(receipt, dict):
                    raise ValueError('invalid source finalization receipt')
                return receipt
            receipts[source] = observe(failures, source, 'finalize', finalize)
        def finalize_credentials():
            try:
                return finalize_controller_credentials(
                    **credential_arguments, controller_finished_boottime_ns=finished)
            except ControllerCredentialLifecycleIncompleteError as exc:
                receipts['credential_prefix'] = exc.prefix
                observe(failures, 'credential-prefix', 'write',
                        lambda: store._write(output / 'credential-prefix.json', _canonical(exc.prefix)))
                raise
        receipts['credential'] = observe(failures, 'credentials', 'finalize', finalize_credentials)
    _abort_collectors(sessions(), failures)
    for name in ('stdout.raw', 'stderr.raw'):
        observe(failures, name, 'seal', lambda name=name: (output / name).chmod(0o400))
    try:
        capture = store.verify(run.run_id)
    except Exception:
        capture = {'workflow_state': 'incomplete-controller-capture'}
    report = {'schema_version': 'ambit.controller-launch-result/v0.7', 'run_id': run.run_id,
              'pid': child.pid, 'process_returncode': workload['process_returncode'],
              'launch_plan_sha256': launch_plan_sha256, 'controller_capture': capture,
              **{role + '_capture': receipts.get(role) for role in ('process', 'filesystem', 'executable', 'network', 'credential')},
              **({'credential_prefix_capture': receipts['credential_prefix']}
                 if 'credential_prefix' in receipts else {}),
              'runtime_context': runtime_context,
              'event_channels_clean': all(isinstance(receipts.get(role), dict)
                    and receipts[role].get(role + '_channel_clean') is True
                    and role + '/health' not in failures and role + '/finalize' not in failures
                    for role in ('process', 'filesystem', 'executable', 'network')),
              'capture_scope': 'enrollment-proposals-controller-event-channels-and-request-boundary-credential-snapshots',
              'full_workflow_qualified': False}
    if failures or workload['stop_reason'] is not None or workload['scope_empty'] is not True:
        report.update(workload_stop_reason=workload['stop_reason'], workload_scope_empty=workload['scope_empty'])
        return _incomplete_launch(store, output, report, failures)

    def publish():
        store._write(output / 'launch-result.json', _canonical(report))
        names = ('launch-result.json', 'stderr.raw', 'stdout.raw', 'task-exit.json',
                 'process-capture/SHA256SUMS', 'filesystem-capture/SHA256SUMS',
                 'executable-capture/SHA256SUMS', 'network-capture/SHA256SUMS',
                 'credential-capture/SHA256SUMS', 'runtime-context/SHA256SUMS')
        manifest = b''.join(f'{_file(output / name)}  {name}\n'.encode() for name in names)
        store._write(output / 'SHA256SUMS', manifest)
        store._sync_directories(output, output.parent)
        return {'schema_version': 'ambit.controller-launch-receipt/v0.7', 'launch_result': report,
                'output_directory': str(output), 'manifest_sha256': hashlib.sha256(manifest).hexdigest(),
                'full_workflow_qualified': False}
    receipt = observe(failures, 'publication', 'seal', publish)
    if receipt is not None:
        return receipt
    report.update(workload_stop_reason=workload['stop_reason'], workload_scope_empty=workload['scope_empty'])
    return _incomplete_launch(store, output, report, failures)
