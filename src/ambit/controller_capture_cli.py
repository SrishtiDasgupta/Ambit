"""Root-only controller enrollment, capture receiver, gated launch and replay."""

from __future__ import annotations

import argparse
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
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .controller_capture import ControllerCaptureStore, _canonical
from .controller_capture_launcher_linux import launch_controller
from .controller_process_capture import verify_controller_process_capture
from .controller_filesystem_capture import verify_controller_filesystem_capture
from .controller_executable_capture import verify_controller_executable_capture
from .controller_network_capture import verify_controller_network_capture
from .controller_network_attribution import materialize_network_attribution, verify_network_attribution
from .controller_credential_capture import capture_controller_credentials, verify_controller_credentials
from .controller_scheduler_rpc import materialize_scheduler_rpc, verify_scheduler_rpc
from .controller_coverage import materialize_controller_coverage, verify_controller_coverage, require_controller_coverage
from .controller_scheduler_coverage import SchedulerCoverageSource, SchedulerInventorySource
from .controller_scheduler_execution_audit import materialize_execution_audit, verify_execution_audit
from .controller_runtime_execution import materialize_runtime_executions, verify_runtime_executions
from .controller_native_execution import materialize_native_executions, verify_native_executions
from .controller_scheduler_inventory import (
    initialize_inventory, seal_inventory, verify_inventory, DEFAULT_ROOT as INVENTORY_ROOT,
)
from .controller_scheduler_inventory_client import REQUEST as INVENTORY_REQUEST
from .controller_process_projection import materialize_controller_process_projection, verify_controller_process_projection
from .controller_scheduler_reconciliation import (
    materialize_controller_scheduler_reconciliation, verify_controller_scheduler_reconciliation,
)
from .slurm_reconciliation_source_replay import (
    KINDS as SLURM_SOURCE_KINDS, materialize_slurm_source_binding, verify_slurm_source_binding,
)
from .controller_capture_linux import observe_controller_process
from .controller_capture_transport import peer_identity, receive_line
from .controller_launch_service import ControllerLaunchService
from .production_native_run_evidence import _file
from .production_native_run_evidence_cli import require_pinned_runtime
from .production_native_run_registry import ProductionNativeRunRegistry, ProductionNativeRunRegistryError
from .storage.jsonl_canonical_records import encode_canonical_record


_REJECTION_DIAGNOSTIC_LOCK = threading.Lock()


def _report_request_rejection(*, store: ControllerCaptureStore, phase: str,
                              peer: tuple[int, int, int] | None, payload: bytes | None,
                              value: object, error: Exception) -> None:
    """Report bounded failure locations without accepting evidence or echoing data.

    Peer credentials come from the local socket; selectors remain untrusted claims.
    Exception messages, filenames, locals and arbitrary request values are omitted.
    """
    request = value if isinstance(value, dict) else {}
    event = request.get('event')
    claimed_event = None
    if (isinstance(event, dict) and isinstance(event.get('kind'), str)
            and event['kind'] in {'begin-tool', 'end-tool', 'terminal'}
            and type(event.get('sequence')) is int and 0 < event['sequence'] < 2**63):
        claimed_event = {'kind': event['kind'], 'sequence': event['sequence']}
    run_id = request.get('run_id')
    run_digest = (hashlib.sha256(run_id.encode('utf-8')).hexdigest()
                  if isinstance(run_id, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:-]{0,127}', run_id)
                  else None)
    failures, seen = [], set()
    current: BaseException | None = error
    while current is not None and len(failures) < 4 and id(current) not in seen:
        seen.add(id(current))
        frames = []
        trace = current.__traceback__
        while trace is not None:
            frame = trace.tb_frame
            frames.append({'module': str(frame.f_globals.get('__name__', 'unknown'))[:80],
                           'function': frame.f_code.co_name[:80], 'line': trace.tb_lineno})
            frames = frames[-8:]
            trace = trace.tb_next
        number = getattr(current, 'errno', None)
        failures.append({'exception_type': type(current).__name__[:80],
                         'errno': number if type(number) is int else None, 'frames': frames})
        current = (current.__cause__ if current.__cause__ is not None else
                   None if current.__suppress_context__ else current.__context__)
    report = {'schema_version': 'ambit.controller-capture-rejection/v0.1',
              'collector_runtime_sha256': store.runtime_sha256, 'phase': phase,
              'peer': None if peer is None else dict(zip(('pid', 'uid', 'gid'), peer)),
              'received_payload_sha256': None if payload is None else hashlib.sha256(payload).hexdigest(),
              'received_payload_bytes': None if payload is None else len(payload),
              'claimed_run_id_sha256': run_digest, 'claimed_event': claimed_event,
              'exceptions': failures, 'accepted_observation': False,
              'request_completion': 'failed-or-incomplete', 'workload_outcome': 'not-established'}
    with _REJECTION_DIAGNOSTIC_LOCK:
        sys.stderr.write(_canonical(report).decode('utf-8'))
        sys.stderr.flush()


def _configuration(arguments: argparse.Namespace) -> ControllerCaptureStore:
    if sys.platform != "linux" or os.geteuid() != 0:
        raise ValueError("controller capture administration requires Linux root")
    require_pinned_runtime(arguments.runtime, arguments.runtime_sha256)
    metadata = arguments.runtime.lstat()
    if metadata.st_uid != 0 or stat.S_IMODE(metadata.st_mode) != 0o555:
        raise ValueError("controller capture runtime must be an immutable root-owned archive")
    interpreter = Path(sys.executable).resolve()
    if interpreter.stat().st_uid != 0 or _file(interpreter) != arguments.python_sha256:
        raise ValueError("controller capture interpreter digest disagrees")
    registry = ProductionNativeRunRegistry(root=arguments.registry_root, read_only=True)
    producer_digest = getattr(arguments, "capture_runtime_sha256", None)
    return ControllerCaptureStore(root=arguments.capture_root, registry=registry,
                                   runtime_sha256=arguments.runtime_sha256 if producer_digest is None else producer_digest)


def _connection(connection: socket.socket, store: ControllerCaptureStore, launches: ControllerLaunchService) -> None:
    with connection:
        connection.settimeout(10)
        phase, peer, payload, value = 'peer-authentication', None, None, None
        try:
            peer = peer_identity(connection)
            pid, uid, _gid = peer
            phase = 'receive-frame'
            payload = receive_line(connection)
            phase = 'decode-request'
            value = json.loads(payload)
            if isinstance(value, dict) and value.get('schema_version') == INVENTORY_REQUEST:
                phase = 'inventory-request'
                result = launches.inventory_request(payload=payload, peer_pid=pid, peer_uid=uid)
            elif isinstance(value, dict) and value.get("schema_version") == "ambit.controller-launch-request/v0.1":
                phase = 'launch-request'
                result = launches.handle(payload=payload, peer_uid=uid)
            else:
                phase = 'proposal-record'
                result = launches.record(peer_pid=pid, peer_uid=uid, payload=payload)
        except (OSError, TypeError, ValueError, RuntimeError) as error:
            try:
                _report_request_rejection(store=store, phase=phase, peer=peer, payload=payload,
                                          value=value, error=error)
            except Exception:
                # Diagnostic I/O cannot replace the original rejection or retry work.
                pass
            result = _canonical({"verification": "fail", "reason": "controller-capture-rejected"})
        try:
            connection.sendall(result)
        except OSError:
            pass


def _worker(connection: socket.socket, store: ControllerCaptureStore, launches: ControllerLaunchService,
            slots: threading.BoundedSemaphore) -> None:
    try:
        _connection(connection, store, launches)
    finally:
        slots.release()


def serve_controller_capture(*, store: ControllerCaptureStore, socket_path: Path, socket_gid: int,
                             profile_root: Path, runtime: Path, inventory_root: Path = INVENTORY_ROOT) -> None:
    """Serve a closed proposal endpoint; enrollment is not a client operation."""
    parent = socket_path.parent
    metadata = parent.lstat()
    if (not socket_path.is_absolute() or ".." in socket_path.parts
            or not stat.S_ISDIR(metadata.st_mode) or stat.S_ISLNK(metadata.st_mode)
            or metadata.st_uid != 0 or metadata.st_gid != socket_gid
            or stat.S_IMODE(metadata.st_mode) != 0o750 or socket_path.exists() or socket_path.is_symlink()):
        raise ValueError("controller capture socket boundary is unsafe or already exists")
    stopped = threading.Event()
    launches = ControllerLaunchService(store=store, profile_root=profile_root, runtime=runtime, stopped=stopped,
                                      inventory_root=inventory_root)
    previous = {number: signal.signal(number, lambda signum, frame: stopped.set())
                for number in (signal.SIGINT, signal.SIGTERM)}
    identity = None
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as server:
            server.bind(str(socket_path))
            os.chown(socket_path, 0, socket_gid)
            os.chmod(socket_path, 0o660)
            metadata = socket_path.lstat()
            identity = (metadata.st_dev, metadata.st_ino)
            server.listen(16)
            server.settimeout(1)
            slots = threading.BoundedSemaphore(4)
            with ThreadPoolExecutor(max_workers=4) as pool:
                while not stopped.is_set():
                    if not slots.acquire(timeout=1):
                        continue
                    try:
                        connection, _address = server.accept()
                    except socket.timeout:
                        slots.release()
                        continue
                    pool.submit(_worker, connection, store, launches, slots)
    finally:
        launches.close()
        for number, handler in previous.items():
            signal.signal(number, handler)
        if identity is not None:
            metadata = socket_path.lstat()
            if stat.S_ISSOCK(metadata.st_mode) and metadata.st_uid == 0 and (metadata.st_dev, metadata.st_ino) == identity:
                socket_path.unlink()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("serve", "enroll", "launch", "verify", "proposals", "verify-process", "verify-filesystem", "verify-executable", "verify-network", "project-process", "verify-projection",
                 "reconcile-scheduler", "verify-scheduler", "capture-credentials", "verify-credentials",
                 "coverage", "verify-coverage", "require-coverage", "init-scheduler-inventory",
                 "seal-scheduler-inventory", "verify-scheduler-inventory", "bind-slurm-sources", "verify-slurm-sources",
                 "audit-scheduler-execs", "verify-scheduler-execs", "attribute-network", "verify-network-attribution", "attribute-scheduler-rpc", "verify-scheduler-rpc",
                 "audit-runtime-execs", "verify-runtime-execs", "audit-native-execs", "verify-native-execs"):
        command = commands.add_parser(name)
        for field in ("registry-root", "capture-root", "runtime"):
            command.add_argument("--" + field, type=Path, required=True)
        command.add_argument("--runtime-sha256", required=True)
        command.add_argument("--python-sha256", required=True)
        if name in {"verify", "proposals", "verify-process", "verify-filesystem", "verify-executable", "verify-network", "project-process", "verify-projection",
                    "reconcile-scheduler", "verify-scheduler", "capture-credentials", "verify-credentials",
                    "coverage", "verify-coverage", "require-coverage", "seal-scheduler-inventory", "verify-scheduler-inventory",
                    "audit-scheduler-execs", "verify-scheduler-execs", "attribute-network", "verify-network-attribution", "attribute-scheduler-rpc", "verify-scheduler-rpc",
                    "audit-runtime-execs", "verify-runtime-execs", "audit-native-execs", "verify-native-execs"}:
            command.add_argument("--capture-runtime-sha256",
                                 help="Expected original capture producer digest; defaults to the loaded runtime digest")
        if name in {"enroll", "verify", "proposals", "capture-credentials"}:
            command.add_argument("--run-id", required=True)
        if name == "serve":
            command.add_argument("--socket", type=Path, required=True)
            command.add_argument("--socket-gid", type=int, required=True)
            command.add_argument("--launch-plan-root", type=Path, required=True)
            command.add_argument('--scheduler-inventory-root', type=Path, default=INVENTORY_ROOT)
        elif name in {'init-scheduler-inventory', 'seal-scheduler-inventory'}:
            command.add_argument('--run-id', required=True)
            command.add_argument('--inventory-root', type=Path, default=INVENTORY_ROOT)
            if name == 'init-scheduler-inventory':
                command.add_argument('--launch-plan', type=Path, required=True)
                command.add_argument('--launch-plan-sha256', required=True)
                command.add_argument('--normalizer', type=Path, required=True)
            else:
                command.add_argument('--process-capture', type=Path, required=True)
                command.add_argument('--process-manifest-sha256', required=True)
        elif name == "enroll":
            command.add_argument("--pid", type=int, required=True)
            command.add_argument("--expected-start-ticks", type=int, required=True)
            command.add_argument("--expected-executable-sha256", required=True)
        elif name == "launch":
            command.add_argument("--launch-plan", type=Path, required=True)
            command.add_argument("--launch-plan-sha256", required=True)
        elif name == "proposals":
            command.add_argument("--output", type=Path, required=True)
        elif name in {"verify-process", "verify-filesystem", "verify-executable", "verify-network", "verify-projection", "verify-scheduler", "verify-credentials", "verify-coverage", "verify-scheduler-inventory", "verify-scheduler-execs", "verify-network-attribution", "verify-scheduler-rpc", "verify-runtime-execs", "verify-native-execs"}:
            command.add_argument("--directory", type=Path, required=True)
            command.add_argument("--manifest-sha256", required=True)
        elif name == 'attribute-scheduler-rpc':
            for field in ('process-capture', 'client-capture', 'service-capture', 'destination'):
                command.add_argument('--' + field, type=Path, required=True)
            for field in ('process-manifest-sha256', 'client-sha256', 'service-sha256'):
                command.add_argument('--' + field, required=True)
        elif name == 'attribute-network':
            for field in ('process-capture', 'network-capture', 'destination'):
                command.add_argument('--' + field, type=Path, required=True)
            for field in ('process-manifest-sha256', 'network-manifest-sha256'):
                command.add_argument('--' + field, required=True)
        elif name == 'audit-native-execs':
            for field in ('process-capture', 'successful-exec-stream', 'destination'):
                command.add_argument('--' + field, type=Path, required=True)
            for field in ('process-manifest-sha256', 'successful-exec-sha256'):
                command.add_argument('--' + field, required=True)
        elif name == 'audit-runtime-execs':
            for field in ('process-capture', 'executable-capture', 'destination'):
                command.add_argument('--' + field, type=Path, required=True)
            for field in ('process-manifest-sha256', 'executable-manifest-sha256'):
                command.add_argument('--' + field, required=True)
            command.add_argument('--selected-executable-sha256', action='append', required=True)
            command.add_argument('--apptainer-executable-sha256', action='append', default=[],
                                 help='Explicitly select the Apptainer command syntax adapter for these observed digests')
        elif name == 'audit-scheduler-execs':
            for field in ('projection', 'executable-capture', 'inventory', 'destination'):
                command.add_argument('--' + field, type=Path, required=True)
            for field in ('projection-manifest-sha256', 'projection-runtime-sha256',
                          'executable-manifest-sha256', 'inventory-manifest-sha256'):
                command.add_argument('--' + field, required=True)
            command.add_argument('--scheduler-reconciliation', nargs=3, action='append', default=[],
                                 metavar=('DIRECTORY', 'MANIFEST_SHA256', 'RUNTIME_SHA256'))
            command.add_argument('--selected-executable-sha256', action='append', required=True)
        elif name in {"coverage", "require-coverage"}:
            command.add_argument("--launch-output", type=Path, required=True)
            command.add_argument("--launch-manifest-sha256", required=True)
            command.add_argument("--scheduler-reconciliation", nargs=3, action='append', default=[],
                                 metavar=('DIRECTORY', 'MANIFEST_SHA256', 'RUNTIME_SHA256'))
            command.add_argument('--scheduler-rpc', nargs=3, metavar=('DIRECTORY', 'MANIFEST_SHA256', 'RUNTIME_SHA256'))
            command.add_argument('--scheduler-inventory', nargs=2, metavar=('DIRECTORY', 'MANIFEST_SHA256'))
            if name == 'coverage':
                command.add_argument("--destination", type=Path, required=True)
        elif name == "capture-credentials":
            command.add_argument("--classification", type=Path, required=True)
            command.add_argument("--classification-sha256", required=True)
            command.add_argument("--destination", type=Path, required=True)
            command.add_argument("--snapshot-sequence", type=int, default=1)
        elif name == "project-process":
            command.add_argument("--process-capture", type=Path, required=True)
            command.add_argument("--process-manifest-sha256", required=True)
            command.add_argument("--destination", type=Path, required=True)
        elif name == 'bind-slurm-sources':
            for kind in SLURM_SOURCE_KINDS:
                command.add_argument('--' + kind, type=Path, nargs=2, required=True, metavar=('RAW', 'NORMALIZED'))
            command.add_argument('--slurm-reconciliation', type=Path, required=True)
            command.add_argument('--destination', type=Path, required=True)
        elif name == 'verify-slurm-sources':
            command.add_argument('--slurm-sources', type=Path, required=True)
            command.add_argument('--slurm-sources-sha256', required=True)
        elif name == "reconcile-scheduler":
            for field in ("controller-projection", "gateway", "slurm-reconciliation", "slurm-sources", "scheduler-normalizer", "destination"):
                command.add_argument("--" + field, type=Path, required=True)
            for field in ("controller-projection-manifest-sha256", "projection-runtime-sha256", "gateway-manifest-sha256",
                          "slurm-result-sha256", "slurm-report-sha256", "slurm-sources-sha256"):
                command.add_argument("--" + field, required=True)
    arguments = parser.parse_args(argv)
    try:
        store = _configuration(arguments)
        if arguments.command == "serve":
            serve_controller_capture(store=store, socket_path=arguments.socket, socket_gid=arguments.socket_gid,
                                      profile_root=arguments.launch_plan_root, runtime=arguments.runtime,
                                      inventory_root=arguments.scheduler_inventory_root)
            return 0
        if arguments.command in {'init-scheduler-inventory', 'seal-scheduler-inventory'}:
            store._root(arguments.run_id)
            root = arguments.inventory_root / arguments.run_id
            if arguments.command == 'init-scheduler-inventory':
                launch = json.loads(store._read(arguments.launch_plan))
                if launch.get('run_id') != arguments.run_id:
                    raise ValueError('scheduler inventory launch run disagrees')
                initialize_inventory(store=store, launch_plan=arguments.launch_plan,
                    launch_plan_sha256=arguments.launch_plan_sha256, inventory_root=root,
                    normalizer_path=arguments.normalizer)
                result = {'run_id': arguments.run_id, 'inventory': str(root), 'status': 'initialized-before-enrollment',
                          'full_workflow_qualified': False, 'verification': 'pass'}
            else:
                result = seal_inventory(store=store, root=root, process_capture=arguments.process_capture,
                    process_manifest_sha256=arguments.process_manifest_sha256)
        elif arguments.command == 'audit-native-execs':
            result = materialize_native_executions(store=store, process_capture=arguments.process_capture,
                process_manifest_sha256=arguments.process_manifest_sha256,
                successful_exec_stream=arguments.successful_exec_stream, successful_exec_sha256=arguments.successful_exec_sha256,
                runtime_sha256=arguments.runtime_sha256, destination=arguments.destination)
        elif arguments.command == 'verify-native-execs':
            result = verify_native_executions(store=store, directory=arguments.directory,
                expected_manifest_sha256=arguments.manifest_sha256, runtime_sha256=arguments.runtime_sha256)
        elif arguments.command == 'audit-runtime-execs':
            result = materialize_runtime_executions(store=store, process_capture=arguments.process_capture,
                process_manifest_sha256=arguments.process_manifest_sha256,
                executable_capture=arguments.executable_capture, executable_manifest_sha256=arguments.executable_manifest_sha256,
                selected_digests=tuple(arguments.selected_executable_sha256), runtime_sha256=arguments.runtime_sha256,
                destination=arguments.destination, apptainer_digests=tuple(arguments.apptainer_executable_sha256))
        elif arguments.command == 'verify-runtime-execs':
            result = verify_runtime_executions(store=store, directory=arguments.directory,
                expected_manifest_sha256=arguments.manifest_sha256, runtime_sha256=arguments.runtime_sha256)
        elif arguments.command == 'verify-scheduler-inventory':
            result = verify_inventory(store=store, root=arguments.directory, expected_manifest_sha256=arguments.manifest_sha256)
        elif arguments.command == 'audit-scheduler-execs':
            result = materialize_execution_audit(store=store, projection=arguments.projection,
                projection_manifest_sha256=arguments.projection_manifest_sha256,
                projection_runtime_sha256=arguments.projection_runtime_sha256,
                executable_capture=arguments.executable_capture, executable_manifest_sha256=arguments.executable_manifest_sha256,
                inventory=arguments.inventory, inventory_manifest_sha256=arguments.inventory_manifest_sha256,
                scheduler_sources=tuple(SchedulerCoverageSource(Path(path), digest, runtime)
                    for path, digest, runtime in arguments.scheduler_reconciliation),
                selected_digests=tuple(arguments.selected_executable_sha256),
                runtime_sha256=arguments.runtime_sha256, destination=arguments.destination)
        elif arguments.command == 'verify-scheduler-execs':
            result = verify_execution_audit(store=store, directory=arguments.directory,
                expected_manifest_sha256=arguments.manifest_sha256, runtime_sha256=arguments.runtime_sha256)
        elif arguments.command == 'attribute-network':
            result = materialize_network_attribution(store=store, process_capture=arguments.process_capture,
                process_manifest_sha256=arguments.process_manifest_sha256, network_capture=arguments.network_capture,
                network_manifest_sha256=arguments.network_manifest_sha256, runtime_sha256=arguments.runtime_sha256,
                destination=arguments.destination)
        elif arguments.command == 'verify-network-attribution':
            result = verify_network_attribution(store=store, directory=arguments.directory,
                expected_manifest_sha256=arguments.manifest_sha256, runtime_sha256=arguments.runtime_sha256)
        elif arguments.command == "enroll":
            subject = observe_controller_process(pid=arguments.pid)
            if (subject.process_start_ticks != arguments.expected_start_ticks
                    or subject.executable_sha256 != arguments.expected_executable_sha256):
                raise ValueError("controller enrollment selector disagrees with host observation")
            result = store.enroll(run_id=arguments.run_id, subject=subject, requester_uid=0)
        elif arguments.command == "launch":
            result = launch_controller(store=store, launch_plan=arguments.launch_plan,
                                       launch_plan_sha256=arguments.launch_plan_sha256, runtime=arguments.runtime)
        elif arguments.command == "verify-process":
            result = verify_controller_process_capture(store=store, directory=arguments.directory,
                                                       expected_manifest_sha256=arguments.manifest_sha256)
        elif arguments.command == "verify-filesystem":
            result = verify_controller_filesystem_capture(store=store, directory=arguments.directory,
                                                         expected_manifest_sha256=arguments.manifest_sha256)
        elif arguments.command == "verify-executable":
            result = verify_controller_executable_capture(store=store, directory=arguments.directory,
                                                         expected_manifest_sha256=arguments.manifest_sha256)
        elif arguments.command == "verify-network":
            result = verify_controller_network_capture(store=store, directory=arguments.directory,
                                                       expected_manifest_sha256=arguments.manifest_sha256)
        elif arguments.command == "capture-credentials":
            result = capture_controller_credentials(store=store, run_id=arguments.run_id,
                classification=arguments.classification, classification_sha256=arguments.classification_sha256,
                destination=arguments.destination, snapshot_sequence=arguments.snapshot_sequence,
                runtime_sha256=arguments.runtime_sha256)
        elif arguments.command == "verify-credentials":
            result = verify_controller_credentials(store=store, directory=arguments.directory,
                expected_manifest_sha256=arguments.manifest_sha256, runtime_sha256=arguments.runtime_sha256)
        elif arguments.command == 'attribute-scheduler-rpc':
            result = materialize_scheduler_rpc(store=store, process_capture=arguments.process_capture,
                process_manifest_sha256=arguments.process_manifest_sha256,
                client_capture=arguments.client_capture, client_sha256=arguments.client_sha256,
                service_capture=arguments.service_capture, service_sha256=arguments.service_sha256,
                runtime_sha256=arguments.runtime_sha256, destination=arguments.destination)
        elif arguments.command == 'verify-scheduler-rpc':
            result = verify_scheduler_rpc(store=store, directory=arguments.directory,
                expected_manifest_sha256=arguments.manifest_sha256, runtime_sha256=arguments.runtime_sha256)
        elif arguments.command == "coverage":
            result = materialize_controller_coverage(store=store, launch_output=arguments.launch_output,
                launch_manifest_sha256=arguments.launch_manifest_sha256, destination=arguments.destination,
                runtime_sha256=arguments.runtime_sha256,
                scheduler_sources=tuple(SchedulerCoverageSource(Path(path), digest, runtime)
                    for path, digest, runtime in arguments.scheduler_reconciliation),
                inventory_source=None if arguments.scheduler_inventory is None else SchedulerInventorySource(
                    Path(arguments.scheduler_inventory[0]), arguments.scheduler_inventory[1]),
                rpc_source=None if arguments.scheduler_rpc is None else SchedulerCoverageSource(
                    Path(arguments.scheduler_rpc[0]), arguments.scheduler_rpc[1], arguments.scheduler_rpc[2]))
        elif arguments.command == "verify-coverage":
            result = verify_controller_coverage(store=store, directory=arguments.directory,
                expected_manifest_sha256=arguments.manifest_sha256, runtime_sha256=arguments.runtime_sha256)
        elif arguments.command == "require-coverage":
            result = require_controller_coverage(store=store, launch_output=arguments.launch_output,
                launch_manifest_sha256=arguments.launch_manifest_sha256,
                scheduler_sources=tuple(SchedulerCoverageSource(Path(path), digest, runtime)
                    for path, digest, runtime in arguments.scheduler_reconciliation),
                inventory_source=None if arguments.scheduler_inventory is None else SchedulerInventorySource(
                    Path(arguments.scheduler_inventory[0]), arguments.scheduler_inventory[1]),
                rpc_source=None if arguments.scheduler_rpc is None else SchedulerCoverageSource(
                    Path(arguments.scheduler_rpc[0]), arguments.scheduler_rpc[1], arguments.scheduler_rpc[2]))
        elif arguments.command == "project-process":
            result = materialize_controller_process_projection(store=store, process_capture=arguments.process_capture,
                process_capture_manifest_sha256=arguments.process_manifest_sha256,
                destination=arguments.destination, runtime_sha256=arguments.runtime_sha256)
        elif arguments.command == "verify-projection":
            result = verify_controller_process_projection(store=store, directory=arguments.directory,
                expected_manifest_sha256=arguments.manifest_sha256, runtime_sha256=arguments.runtime_sha256)
        elif arguments.command in {'bind-slurm-sources', 'verify-slurm-sources'}:
            if arguments.command == 'bind-slurm-sources':
                path = arguments.destination
                digest = materialize_slurm_source_binding(store=store,
                    reconciliation=arguments.slurm_reconciliation, destination=path,
                    source_pairs={kind: tuple(getattr(arguments, kind.replace('-', '_'))) for kind in SLURM_SOURCE_KINDS})
            else:
                path, digest = arguments.slurm_sources, arguments.slurm_sources_sha256
            replay = verify_slurm_source_binding(store=store, source_binding=path, expected_sha256=digest)
            result = {'source_binding': str(path), 'source_binding_sha256': digest, 'run_id': replay.result.run_id,
                      'disposition': replay.result.disposition.value, 'snapshot_count': 4,
                      'raw_source_replay': 'pass', 'platform_qualified': False, 'verification': 'pass'}
        elif arguments.command == "reconcile-scheduler":
            result = materialize_controller_scheduler_reconciliation(store=store,
                controller_projection=arguments.controller_projection,
                controller_projection_manifest_sha256=arguments.controller_projection_manifest_sha256,
                projection_runtime_sha256=arguments.projection_runtime_sha256,
                gateway=arguments.gateway, gateway_manifest_sha256=arguments.gateway_manifest_sha256,
                slurm_reconciliation=arguments.slurm_reconciliation, slurm_result_sha256=arguments.slurm_result_sha256,
                slurm_sources=arguments.slurm_sources, slurm_sources_sha256=arguments.slurm_sources_sha256,
                slurm_report_sha256=arguments.slurm_report_sha256, normalizer_path=arguments.scheduler_normalizer,
                runtime_sha256=arguments.runtime_sha256, destination=arguments.destination)
        elif arguments.command == "verify-scheduler":
            result = verify_controller_scheduler_reconciliation(store=store, directory=arguments.directory,
                expected_manifest_sha256=arguments.manifest_sha256, runtime_sha256=arguments.runtime_sha256)
        elif arguments.command == "proposals":
            store._directory(arguments.output.parent)
            records = store.proposals(arguments.run_id)
            payload = b"".join(encode_canonical_record(value) for value in sorted(records, key=lambda item: item.envelope.record_id))
            store._write(arguments.output, payload)
            result = {**store.verify(arguments.run_id), "proposal_stream_sha256": hashlib.sha256(payload).hexdigest(),
                      "output": str(arguments.output)}
        else:
            result = store.verify(arguments.run_id)
        require_pinned_runtime(arguments.runtime, arguments.runtime_sha256)
    except (OSError, TypeError, ValueError, RuntimeError, ProductionNativeRunRegistryError, subprocess.SubprocessError) as exc:
        print(f"ambit-controller-capture: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 65
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
