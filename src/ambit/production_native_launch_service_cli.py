"""Resident node and coordinator services for scheduler-native launch events."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import signal
import socket
import ssl
import stat
import struct
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .production_distributed_launch_transport_tls import (
    production_launch_client_ssl_context,
    production_launch_peer_certificate_sha256,
    production_launch_server_ssl_context,
)
from .production_native_launch_client import (
    PRODUCTION_NATIVE_JOB_FINALIZATION_REQUEST_SCHEMA_V01,
    ProductionNativeLaunchClientError,
    ProductionNativeLaunchClientRequest,
    decode_production_native_job_finalization_request,
    decode_production_native_launch_client_request,
    encode_production_native_launch_client_request,
)
from .production_native_apptainer_observation import (
    observe_production_native_apptainer_invocation,
    write_production_native_apptainer_invocation,
)
from .production_native_launch_coordinator import (
    ProductionNativeLaunchCoordinator,
    ProductionNativeLaunchCoordinatorError,
)
from .production_native_launch_coordinator_service import (
    ProductionNativeLaunchCoordinatorServiceError,
    handle_production_native_launch_coordinator_request,
)
from .production_native_launch_evidence import (
    ProductionNativeLaunchEvidenceError,
    ProductionNativeLaunchEvidenceStore,
)
from .production_native_launch_qualification import (
    ProductionNativeLaunchQualificationError,
    verify_production_native_launch_qualification,
)
from .production_native_evidence_transfer import (
    ProductionNativeEvidenceTransferError,
    ProductionNativeEvidenceTransferStore,
    build_production_native_node_evidence_bundle,
    transfer_production_native_node_evidence_bundle,
)
from .production_native_slurm_admission import ProductionNativeSlurmAdmissionError
from .production_native_slurm_admission_linux import (
    ProductionNativeSlurmAdmissionLinuxSystem,
)
from .production_native_node_lifecycle import (
    ProductionNativeNodeLifecycle,
    ProductionNativeNodeLifecycleError,
    production_native_step_node_root,
)
from .production_native_run_admission_resolver import (
    ProductionNativeRunAdmissionResolver,
    ProductionNativeRunAdmissionResolverError,
)
from .production_native_run_registry import (
    ProductionNativeRunRegistry,
    ProductionNativeRunRegistryError,
)
from .production_native_run_registry_cli import (
    ProductionNativeRunRegistryCliError,
    register_run,
)
from .schemas.production_distributed_capture import ProductionNodeCaptureTerminal


_MAX_MESSAGE_BYTES = 64 * 1024
_MAX_FAILURE_SUMMARY_BYTES = 512


class ProductionNativeLaunchServiceError(RuntimeError):
    """Raised when a resident launch service boundary is unsafe."""


def _failure_summary(error: BaseException) -> str:
    """Return a bounded single-line cause chain suitable for the service journal."""

    parts: list[str] = []
    current: BaseException | None = error
    seen: set[int] = set()
    while current is not None and id(current) not in seen and len(parts) < 4:
        seen.add(id(current))
        message = " ".join(str(current).split()) or "no detail"
        parts.append(f"{type(current).__name__}: {message}")
        current = current.__cause__ or current.__context__
    summary = "; caused_by=".join(parts)
    payload = summary.encode("utf-8")
    if len(payload) <= _MAX_FAILURE_SUMMARY_BYTES:
        return summary
    return payload[:_MAX_FAILURE_SUMMARY_BYTES].decode(
        "utf-8", errors="ignore"
    ).rstrip()


def _report_service_failure(prefix: str, error: BaseException) -> None:
    """Write one bounded diagnostic line while retaining nested causes."""

    print(
        f"{prefix}: {_failure_summary(error)}",
        file=sys.stderr,
        flush=True,
    )


def _receive_line(connection: socket.socket, *, allow_eof: bool = False) -> bytes:
    payload = bytearray()
    while True:
        chunk = connection.recv(4096)
        if not chunk:
            break
        payload.extend(chunk)
        if len(payload) > _MAX_MESSAGE_BYTES:
            raise ProductionNativeLaunchServiceError("request exceeds its bound")
        if payload.endswith(b"\n"):
            break
    if allow_eof and not payload:
        return b""
    if not payload.endswith(b"\n"):
        raise ProductionNativeLaunchServiceError("request is incomplete")
    return bytes(payload)


def _peer_uid(connection: socket.socket) -> int:
    credentials = connection.getsockopt(
        socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i")
    )
    _pid, uid, _gid = struct.unpack("3i", credentials)
    return uid


def _safe_socket_cleanup(path: Path, trusted_uid: int) -> None:
    try:
        metadata = path.lstat()
    except FileNotFoundError:
        return
    if not stat.S_ISSOCK(metadata.st_mode) or metadata.st_uid != trusted_uid:
        raise ProductionNativeLaunchServiceError(
            "event socket changed identity before cleanup"
        )
    path.unlink()


def _prepare_socket_path(path: Path, trusted_uid: int) -> None:
    """Remove only a stale socket below an exact trusted private directory."""

    try:
        parent = path.parent.lstat()
    except OSError as exc:
        raise ProductionNativeLaunchServiceError(
            "event socket parent is unavailable"
        ) from exc
    if (
        not stat.S_ISDIR(parent.st_mode)
        or stat.S_ISLNK(parent.st_mode)
        or parent.st_uid != trusted_uid
        or stat.S_IMODE(parent.st_mode) != 0o700
    ):
        raise ProductionNativeLaunchServiceError("event socket parent is unsafe")
    _safe_socket_cleanup(path, trusted_uid)


def _certificate_map(values: list[str]) -> dict[str, str]:
    result: dict[str, str] = {}
    for value in values:
        node, separator, digest = value.partition("=")
        if (
            separator != "="
            or not node
            or node in result
            or len(digest) != 64
            or any(character not in "0123456789abcdef" for character in digest)
        ):
            raise ProductionNativeLaunchServiceError(
                "trusted node certificate mapping is invalid"
            )
        result[node] = digest
    if len(result) < 2:
        raise ProductionNativeLaunchServiceError(
            "trusted node certificate set is incomplete"
        )
    return result


def _coordinator_connection(
    connection: ssl.SSLSocket,
    *,
    coordinator: ProductionNativeLaunchCoordinator,
    transfer_store: ProductionNativeEvidenceTransferStore,
    certificates: dict[str, str],
    authorization_timeout_seconds: int,
) -> None:
    digest = production_launch_peer_certificate_sha256(connection)
    nodes = tuple(node for node, expected in certificates.items() if expected == digest)
    if len(nodes) != 1:
        raise ProductionNativeLaunchServiceError(
            "TLS peer is not one exact trusted compute node"
        )
    connection.settimeout(float(authorization_timeout_seconds))
    while True:
        payload = _receive_line(connection, allow_eof=True)
        if not payload:
            return
        try:
            request = json.loads(payload)
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            raise ProductionNativeLaunchServiceError(
                "coordinator request is invalid"
            ) from exc
        transfer = isinstance(request, dict) and request.get("action") in {
            "begin", "chunk", "commit"
        }
        if transfer:
            response = transfer_store.accept(payload, expected_node=nodes[0])
        else:
            if isinstance(request, dict) and request.get("action") == "finalize":
                terminal = request.get("terminal")
                step_number = request.get("step_number")
                if not isinstance(terminal, dict):
                    raise ProductionNativeLaunchServiceError(
                        "terminal request lacks transferred evidence"
                    )
                transfer_store.verify_terminal(
                    terminal=terminal,
                    step_number=step_number,  # type: ignore[arg-type]
                )
            response = handle_production_native_launch_coordinator_request(
                coordinator=coordinator,
                peer_node=nodes[0],
                payload=payload,
                authorization_timeout_seconds=authorization_timeout_seconds,
            )
        connection.sendall(response)
        # Ordinary launch RPCs are single request/reply. Only a bounded
        # manifest/chunk/commit transfer reuses its authenticated connection.
        if not transfer or request["action"] == "commit":
            return


def serve_coordinator(arguments: argparse.Namespace) -> None:
    if os.geteuid() != 0:
        raise ProductionNativeLaunchServiceError("coordinator requires root")
    system = ProductionNativeSlurmAdmissionLinuxSystem(
        scontrol=arguments.scontrol,
        scontrol_sha256=arguments.scontrol_sha256,
        address_resolver=arguments.address_resolver,
        address_resolver_sha256=arguments.address_resolver_sha256,
    )
    registry = ProductionNativeRunRegistry(
        root=arguments.run_registry_root,
        trusted_uid=0,
    )
    resolver = ProductionNativeRunAdmissionResolver(
        registry=registry,
        system=system,
    )
    evidence = ProductionNativeLaunchEvidenceStore(
        root=arguments.evidence_root, trusted_uid=0
    )
    transfer_store = ProductionNativeEvidenceTransferStore(
        root=arguments.evidence_root, trusted_uid=0
    )
    coordinator = ProductionNativeLaunchCoordinator(resolver, evidence=evidence)
    certificates = _certificate_map(arguments.trusted_node_certificate)
    context = production_launch_server_ssl_context(
        certificate=arguments.certificate,
        private_key=arguments.private_key,
        certificate_authority=arguments.certificate_authority,
    )
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind((arguments.bind_address, arguments.port))
    listener.listen(128)
    stopping = False

    def stop(_signum: int, _frame: object) -> None:
        nonlocal stopping
        stopping = True
        listener.close()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        with ThreadPoolExecutor(max_workers=256) as workers:
            while not stopping:
                try:
                    raw, _address = listener.accept()
                except OSError:
                    if stopping:
                        break
                    raise
                try:
                    connection = context.wrap_socket(raw, server_side=True)
                except (OSError, ssl.SSLError):
                    raw.close()
                    continue

                def handle(peer: ssl.SSLSocket = connection) -> None:
                    with peer:
                        try:
                            _coordinator_connection(
                                peer,
                                coordinator=coordinator,
                                transfer_store=transfer_store,
                                certificates=certificates,
                                authorization_timeout_seconds=(
                                    arguments.authorization_timeout_seconds
                                ),
                            )
                        except Exception as exc:
                            _report_service_failure(
                                "ambit-native-launch-coordinator-v01", exc
                            )

                workers.submit(handle)
    finally:
        listener.close()


def _forward_to_coordinator(
    payload: bytes, arguments: argparse.Namespace, context: ssl.SSLContext
) -> bytes:
    raw = socket.create_connection(
        (arguments.coordinator_address, arguments.coordinator_port),
        timeout=float(arguments.timeout_seconds),
    )
    with context.wrap_socket(
        raw, server_hostname=arguments.coordinator_server_hostname
    ) as connection:
        if (
            production_launch_peer_certificate_sha256(connection)
            != arguments.coordinator_certificate_sha256
        ):
            raise ProductionNativeLaunchServiceError(
                "coordinator certificate digest disagrees"
            )
        connection.settimeout(float(arguments.timeout_seconds))
        connection.sendall(payload)
        return _receive_line(connection)


def _local_response(disposition: str) -> bytes:
    return (
        '{"disposition":"' + disposition + '","verification":"pass"}\n'
    ).encode("ascii")


class _CoordinatorTransferSession:
    """One authenticated, ordered request/reply stream; no implicit reconnect."""

    def __init__(self, arguments: argparse.Namespace, context: ssl.SSLContext) -> None:
        self.arguments = arguments
        self.context = context
        self.connection: ssl.SSLSocket | None = None
        self.failed = False

    def __enter__(self) -> _CoordinatorTransferSession:
        return self

    def __exit__(self, *_exceptions: object) -> None:
        if self.connection is not None:
            self.connection.close()
            self.connection = None

    def __call__(self, payload: bytes) -> bytes:
        if self.failed:
            raise ProductionNativeLaunchServiceError("evidence transfer connection already failed")
        try:
            if self.connection is None:
                args = self.arguments
                raw = socket.create_connection(
                    (args.coordinator_address, args.coordinator_port),
                    timeout=float(args.timeout_seconds),
                )
                try:
                    self.connection = self.context.wrap_socket(
                        raw, server_hostname=args.coordinator_server_hostname)
                except Exception:
                    raw.close()
                    raise
                if production_launch_peer_certificate_sha256(self.connection) != args.coordinator_certificate_sha256:
                    raise ProductionNativeLaunchServiceError("coordinator certificate digest disagrees")
                self.connection.settimeout(float(args.timeout_seconds))
            self.connection.sendall(payload)
            return _receive_line(self.connection)
        except Exception:
            self.failed = True
            self.__exit__()
            raise


def _coordinator_disposition(payload: bytes, expected: str) -> None:
    try:
        document = json.loads(payload)
    except (TypeError, ValueError) as exc:
        raise ProductionNativeLaunchServiceError(
            "coordinator response is invalid"
        ) from exc
    if document != {"disposition": expected, "verification": "pass"}:
        raise ProductionNativeLaunchServiceError(
            "coordinator response disagrees"
        )


def _admission_document(
    payload: bytes, *, run_id: str, attempt_ordinal: int,
    job_id: int, step_number: int
) -> dict[str, object] | None:
    try:
        document = json.loads(payload)
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ProductionNativeLaunchServiceError(
            "coordinator admission response is invalid"
        ) from exc
    if document == {"disposition": "not-admitted", "verification": "pass"}:
        return None
    nodes = document.get("allocated_nodes") if isinstance(document, dict) else None
    count = document.get("expected_task_count") if isinstance(document, dict) else None
    base_fields = {
        "allocated_nodes", "attempt_ordinal", "cluster_name", "disposition",
        "expected_task_count", "job_id", "plan_created_at_utc",
        "request_sha256", "run_id", "step_number", "verification",
    }
    invocation_fields = {
        "workload_image_sha256", "workload_command_argv_sha256",
        "apptainer_executable_sha256",
    }
    invocation_set_fields = {
        "workload_image_sha256", "workload_command_argv_sha256",
        "apptainer_executable_sha256s",
    }
    invocation_double_set_fields = {
        "workload_image_sha256", "workload_command_argv_sha256s",
        "apptainer_executable_sha256s",
    }
    fields = set(document) if isinstance(document, dict) else set()
    has_invocation = fields == base_fields | invocation_fields
    has_invocation_set = fields == base_fields | invocation_set_fields
    has_invocation_double_set = fields == base_fields | invocation_double_set_fields
    if (
        not isinstance(document, dict)
        or fields not in (
            base_fields,
            base_fields | invocation_fields,
            base_fields | invocation_set_fields,
            base_fields | invocation_double_set_fields,
        )
        or document.get("disposition") != "admitted"
        or document.get("verification") != "pass"
        or document.get("job_id") != job_id
        or document.get("step_number") != step_number
        or document.get("run_id") != run_id
        or document.get("attempt_ordinal") != attempt_ordinal
        or not isinstance(document.get("cluster_name"), str)
        or not isinstance(document.get("request_sha256"), str)
        or not isinstance(document.get("plan_created_at_utc"), str)
        or not document["plan_created_at_utc"].endswith("Z")
        or len(document["request_sha256"]) != 64
        or not isinstance(nodes, list)
        or len(nodes) < 2
        or nodes != sorted(set(nodes))
        or not all(isinstance(node, str) and node for node in nodes)
        or isinstance(count, bool)
        or not isinstance(count, int)
        or count < len(nodes)
        or count % len(nodes) != 0
        or (
            has_invocation
            and any(
                not isinstance(document.get(field), str)
                or len(document[field]) != 64
                or any(
                    character not in "0123456789abcdef"
                    for character in document[field]
                )
                for field in invocation_fields
            )
        )
        or (
            has_invocation_set
            and (
                any(
                    not isinstance(document.get(field), str)
                    or len(document[field]) != 64
                    for field in (
                        "workload_image_sha256",
                        "workload_command_argv_sha256",
                    )
                )
                or not isinstance(document.get("apptainer_executable_sha256s"), list)
                or not document["apptainer_executable_sha256s"]
                or document["apptainer_executable_sha256s"]
                != sorted(set(document["apptainer_executable_sha256s"]))
                or any(
                    not isinstance(value, str)
                    or len(value) != 64
                    or any(character not in "0123456789abcdef" for character in value)
                    for value in document["apptainer_executable_sha256s"]
                )
            )
        )
        or (
            has_invocation_double_set
            and (
                not isinstance(document.get("workload_image_sha256"), str)
                or len(document["workload_image_sha256"]) != 64
                or any(
                    not isinstance(document.get(field), list)
                    or not document[field]
                    or document[field] != sorted(set(document[field]))
                    or any(
                        not isinstance(value, str)
                        or len(value) != 64
                        or any(
                            character not in "0123456789abcdef"
                            for character in value
                        )
                        for value in document[field]
                    )
                    for field in (
                        "workload_command_argv_sha256s",
                        "apptainer_executable_sha256s",
                    )
                )
            )
        )
    ):
        raise ProductionNativeLaunchServiceError(
            "coordinator admission response is invalid"
        )
    return document


def _retain_apptainer_invocation(
    *,
    request: ProductionNativeLaunchClientRequest,
    admission: dict[str, object],
    lifecycle: ProductionNativeNodeLifecycle,
) -> None:
    invocation_fields = (
        "apptainer_executable_sha256",
        "workload_image_sha256",
        "workload_command_argv_sha256",
    )
    expected_apptainer = admission.get("apptainer_executable_sha256")
    expected_apptainer_set = admission.get("apptainer_executable_sha256s")
    expected_workload_set = admission.get("workload_command_argv_sha256s")
    expected = (
        expected_apptainer if expected_apptainer_set is None else expected_apptainer_set,
        admission.get("workload_image_sha256"),
        (
            admission.get("workload_command_argv_sha256")
            if expected_workload_set is None
            else expected_workload_set
        ),
    )
    if expected == (None, None, None):
        if request.job_argv is not None:
            raise ProductionNativeLaunchServiceError(
                "legacy admission received an unbound job argv"
            )
        return
    if (
        request.job_argv is None
        or request.global_task_id is None
        or request.local_task_id is None
        or request.task_pid is None
        or not isinstance(expected[1], str)
        or not (
            isinstance(expected[2], str)
            or isinstance(expected[2], list)
            and expected[2]
            and all(isinstance(value, str) for value in expected[2])
        )
        or not (
            isinstance(expected[0], str)
            or (
                isinstance(expected[0], list)
                and expected[0]
                and all(isinstance(value, str) for value in expected[0])
            )
        )
    ):
        raise ProductionNativeLaunchServiceError(
            "rank authorization lacks an exact invocation identity"
        )
    coordination_root, _seal_root = lifecycle.evidence_roots()
    destination = (
        coordination_root
        / f"job_{request.job_id}"
        / f"step_{request.step_number}"
        / "invocations"
        / f"{os.uname().nodename}.{request.local_task_id}.json"
    )
    observation = observe_production_native_apptainer_invocation(
        run_id=request.run_id,
        cluster_name=admission["cluster_name"],  # type: ignore[arg-type]
        job_id=request.job_id,
        step_number=request.step_number,
        node_name=os.uname().nodename,
        global_task_id=request.global_task_id,
        local_task_id=request.local_task_id,
        task_pid=request.task_pid,
        job_argv=request.job_argv,
        expected_apptainer_sha256=(
            expected[0] if isinstance(expected[0], str) else None
        ),
        expected_apptainer_sha256s=(
            tuple(expected[0]) if isinstance(expected[0], list) else None
        ),
        expected_image_sha256=expected[1],  # type: ignore[arg-type]
        expected_workload_argv_sha256=(
            expected[2] if isinstance(expected[2], str) else None
        ),
        expected_workload_argv_sha256s=(
            tuple(expected[2]) if isinstance(expected[2], list) else None
        ),
    )
    try:
        write_production_native_apptainer_invocation(destination, observation)
    except OSError as exc:
        raise ProductionNativeLaunchServiceError(
            "rank invocation observation cannot be retained"
        ) from exc


def _finalize_native_step(
    *,
    key: tuple[str, int, int, int],
    arguments: argparse.Namespace,
    context: ssl.SSLContext,
    lifecycle: ProductionNativeNodeLifecycle,
    admissions: dict[tuple[str, int, int, int], dict[str, object]],
    admissions_lock: threading.Condition,
    activations: dict[tuple[str, int, int, int], str],
    terminals: dict[
        tuple[str, int, int, int], ProductionNodeCaptureTerminal
    ],
) -> None:
    response = _node_request(
        encode_production_native_launch_client_request(
            ProductionNativeLaunchClientRequest(
                action="finalize",
                run_id=key[0],
                attempt_ordinal=key[1],
                job_id=key[2],
                step_number=key[3],
            )
        ),
        arguments=arguments,
        context=context,
        lifecycle=lifecycle,
        admissions=admissions,
        admissions_lock=admissions_lock,
        activations=activations,
        terminals=terminals,
    )
    if json.loads(response) != {
        "disposition": "finalized",
        "verification": "pass",
    }:
        raise ProductionNativeLaunchServiceError(
            "job epilog step finalization response is invalid"
        )


def _node_request(
    payload: bytes,
    *,
    arguments: argparse.Namespace,
    context: ssl.SSLContext,
    lifecycle: ProductionNativeNodeLifecycle,
    admissions: dict[tuple[str, int, int, int], dict[str, object]],
    admissions_lock: threading.Condition,
    activations: dict[tuple[str, int, int, int], str],
    terminals: dict[
        tuple[str, int, int, int], ProductionNodeCaptureTerminal
    ] | None = None,
) -> bytes:
    if terminals is None:
        terminals = {}
    try:
        envelope = json.loads(payload)
    except (TypeError, ValueError, json.JSONDecodeError):
        envelope = None
    if isinstance(envelope, dict) and envelope.get("schema_version") == (
        PRODUCTION_NATIVE_JOB_FINALIZATION_REQUEST_SCHEMA_V01
    ):
        fallback = decode_production_native_job_finalization_request(payload)
        selector = (
            fallback.run_id,
            fallback.attempt_ordinal,
            fallback.job_id,
        )
        with admissions_lock:
            remembered_steps = {
                key[3]
                for key in set(admissions) | set(activations)
                if key[:3] == selector
            }
        recovered_steps = set(
            lifecycle.recoverable_steps(
                run_id=fallback.run_id,
                job_id=fallback.job_id,
            )
        )
        keys = tuple(
            (*selector, step_number)
            for step_number in sorted(remembered_steps | recovered_steps)
        )
        if not keys:
            raise ProductionNativeLaunchServiceError(
                "job epilog found no admitted measured step"
            )
        failures: list[Exception] = []
        for key in keys:
            try:
                _finalize_native_step(
                    key=key,
                    arguments=arguments,
                    context=context,
                    lifecycle=lifecycle,
                    admissions=admissions,
                    admissions_lock=admissions_lock,
                    activations=activations,
                    terminals=terminals,
                )
            except Exception as exc:
                failures.append(exc)
        if failures:
            raise ProductionNativeLaunchServiceError(
                "job epilog could not finalize every measured step"
            ) from failures[0]
        return _local_response("job-finalized")
    request = decode_production_native_launch_client_request(payload)
    key = (
        request.run_id,
        request.attempt_ordinal,
        request.job_id,
        request.step_number,
    )
    if request.action == "probe":
        response = _forward_to_coordinator(payload, arguments, context)
        document = _admission_document(
            response,
            run_id=request.run_id,
            attempt_ordinal=request.attempt_ordinal,
            job_id=request.job_id,
            step_number=request.step_number,
        )
        if document is None:
            return response
        with admissions_lock:
            prior = admissions.get(key)
            if prior is not None and prior != document:
                raise ProductionNativeLaunchServiceError(
                    "coordinator admission identity changed"
                )
            admissions[key] = document
        return _local_response("admitted")
    if request.action == "register" and request.local_task_id == 0:
        with admissions_lock:
            admission = admissions.get(key)
            if admission is None:
                raise ProductionNativeLaunchServiceError(
                    "rank registration lacks an admitted allocation"
                )
            while activations.get(key) == "activating":
                if not admissions_lock.wait(float(arguments.timeout_seconds)):
                    raise ProductionNativeLaunchServiceError(
                        "sensor activation did not complete before the deadline"
                    )
            state = activations.get(key)
            if state == "failed":
                raise ProductionNativeLaunchServiceError(
                    "sensor activation previously failed"
                )
            activate = state is None
            if activate:
                activations[key] = "activating"
        if activate:
            try:
                lifecycle.activate(
                    job_id=request.job_id,
                    step_number=request.step_number,
                    global_task_id=request.global_task_id,  # type: ignore[arg-type]
                    local_task_id=request.local_task_id,
                    task_pid=request.task_pid,  # type: ignore[arg-type]
                    run_id=admission["run_id"],  # type: ignore[arg-type]
                    cluster_name=admission["cluster_name"],  # type: ignore[arg-type]
                    request_sha256=admission["request_sha256"],  # type: ignore[arg-type]
                    allocated_nodes=tuple(admission["allocated_nodes"]),  # type: ignore[arg-type]
                    expected_task_count=admission["expected_task_count"],  # type: ignore[arg-type]
                    plan_created_at_utc=admission["plan_created_at_utc"],  # type: ignore[arg-type]
                    workload_image_sha256=admission.get("workload_image_sha256"),  # type: ignore[arg-type]
                    workload_command_argv_sha256=admission.get("workload_command_argv_sha256"),  # type: ignore[arg-type]
                    workload_command_argv_sha256s=(
                        tuple(admission["workload_command_argv_sha256s"])
                        if isinstance(admission.get("workload_command_argv_sha256s"), list)
                        else None
                    ),
                    apptainer_executable_sha256=admission.get("apptainer_executable_sha256"),  # type: ignore[arg-type]
                    apptainer_executable_sha256s=(
                        tuple(admission["apptainer_executable_sha256s"])
                        if isinstance(admission.get("apptainer_executable_sha256s"), list)
                        else None
                    ),
                )
                ready = ProductionNativeLaunchClientRequest(
                    action="ready",
                    run_id=request.run_id,
                    attempt_ordinal=request.attempt_ordinal,
                    job_id=request.job_id,
                    step_number=request.step_number,
                )
                response = _forward_to_coordinator(
                    encode_production_native_launch_client_request(ready),
                    arguments,
                    context,
                )
                _coordinator_disposition(response, "ready")
            except Exception:
                with admissions_lock:
                    activations[key] = "failed"
                    admissions_lock.notify_all()
                raise
            with admissions_lock:
                activations[key] = "ready"
                admissions_lock.notify_all()
    if request.action == "register" and request.local_task_id != 0:
        with admissions_lock:
            if admissions.get(key) is None:
                raise ProductionNativeLaunchServiceError(
                    "rank registration lacks an admitted allocation"
                )
            while activations.get(key) in {None, "activating"}:
                if not admissions_lock.wait(float(arguments.timeout_seconds)):
                    raise ProductionNativeLaunchServiceError(
                        "rank identity waited past sensor activation"
                    )
            if activations.get(key) != "ready":
                raise ProductionNativeLaunchServiceError(
                    "rank identity lacks a ready sensor activation"
                )
        lifecycle.register_rank(
            job_id=request.job_id,
            step_number=request.step_number,
            local_task_id=request.local_task_id,  # type: ignore[arg-type]
            task_pid=request.task_pid,  # type: ignore[arg-type]
        )
    if request.action == "authorize":
        with admissions_lock:
            admission = admissions.get(key)
            if admission is None:
                raise ProductionNativeLaunchServiceError(
                    "rank authorization lacks a ready admitted allocation"
                )
            while activations.get(key) in {None, "activating"}:
                if not admissions_lock.wait(float(arguments.timeout_seconds)):
                    raise ProductionNativeLaunchServiceError(
                        "rank authorization waited past sensor activation"
                    )
            if activations.get(key) != "ready":
                raise ProductionNativeLaunchServiceError(
                    "rank authorization lacks a ready admitted allocation"
                )
            retained_admission = dict(admission)
        _retain_apptainer_invocation(
            request=request,
            admission=retained_admission,
            lifecycle=lifecycle,
        )
    if request.action == "finalize":
        with admissions_lock:
            while activations.get(key) == "finalizing":
                if not admissions_lock.wait(float(arguments.timeout_seconds)):
                    raise ProductionNativeLaunchServiceError(
                        "sensor finalization did not complete before the deadline"
                    )
            state = activations.get(key)
            if state in {"terminal-qualified", "terminal-unqualified"}:
                return _local_response("finalized")
            if state == "activating":
                raise ProductionNativeLaunchServiceError(
                    "sensor finalization raced activation"
                )
            activations[key] = "finalizing"
        terminal_record = terminals.get(key)
        if terminal_record is None:
            try:
                try:
                    terminal_record = lifecycle.load_terminal(
                        job_id=request.job_id, step_number=request.step_number
                    )
                except ProductionNativeNodeLifecycleError:
                    terminal_record = lifecycle.finalize(
                        job_id=request.job_id, step_number=request.step_number
                    )
                terminals[key] = terminal_record
            except Exception as exc:
                with admissions_lock:
                    activations[key] = "terminal-failed"
                    admissions_lock.notify_all()
                raise ProductionNativeLaunchServiceError(
                    "sensor finalization failed before terminal evidence was retained"
                ) from exc
        try:
            coordination_root, seal_root = lifecycle.evidence_roots()
            bundle = build_production_native_node_evidence_bundle(
                terminal_path=(
                    coordination_root
                    / f"job_{request.job_id}"
                    / f"step_{request.step_number}"
                    / f"capture-terminal.{terminal_record.node_name}.json"
                ),
                seal_root=production_native_step_node_root(
                    root=seal_root,
                    job_id=request.job_id,
                    step_number=request.step_number,
                    node_name=terminal_record.node_name,
                ),
                step_number=request.step_number,
                trusted_uid=0,
            )
            with _CoordinatorTransferSession(arguments, context) as send:
                transfer_production_native_node_evidence_bundle(bundle=bundle, send=send)
            terminal_request = ProductionNativeLaunchClientRequest(
                action="finalize",
                run_id=request.run_id,
                attempt_ordinal=request.attempt_ordinal,
                job_id=request.job_id,
                step_number=request.step_number,
                terminal=terminal_record,
            )
            response = _forward_to_coordinator(
                encode_production_native_launch_client_request(terminal_request),
                arguments,
                context,
            )
            _coordinator_disposition(response, "terminal-retained")
        except Exception as exc:
            # A lost or rejected terminal acknowledgement is also unfinished
            # evidence transfer. Never leave later finalizers waiting for an
            # owner that already raised; retain the sealed terminal for retry.
            with admissions_lock:
                activations[key] = "terminal-pending-transfer"
                admissions_lock.notify_all()
            raise ProductionNativeLaunchServiceError(
                "node evidence transfer preparation failed: "
                f"{_failure_summary(exc)}"
            ) from exc
        with admissions_lock:
            activations[key] = (
                "terminal-qualified"
                if terminal_record.qualified
                else "terminal-unqualified"
            )
            admissions_lock.notify_all()
        return _local_response("finalized")
    return _forward_to_coordinator(payload, arguments, context)


def serve_node(arguments: argparse.Namespace) -> None:
    if os.geteuid() != 0:
        raise ProductionNativeLaunchServiceError("node service requires root")
    socket_path = arguments.socket
    if (
        not socket_path.is_absolute()
        or socket_path == Path("/")
        or ".." in socket_path.parts
    ):
        raise ProductionNativeLaunchServiceError(
            "node event socket is unavailable or unsafe"
        )
    _prepare_socket_path(socket_path, 0)
    context = production_launch_client_ssl_context(
        certificate=arguments.certificate,
        private_key=arguments.private_key,
        certificate_authority=arguments.certificate_authority,
    )
    lifecycle = ProductionNativeNodeLifecycle(
        helper=arguments.sensor_lifecycle_helper,
        helper_sha256=arguments.sensor_lifecycle_helper_sha256,
        profile=arguments.sensor_lifecycle_profile,
        profile_sha256=arguments.sensor_lifecycle_profile_sha256,
    )
    admissions: dict[tuple[str, int, int, int], dict[str, object]] = {}
    admissions_lock = threading.Condition()
    activations: dict[tuple[str, int, int, int], str] = {}
    terminals: dict[
        tuple[str, int, int, int], ProductionNodeCaptureTerminal
    ] = {}
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    stopping = False

    def stop(_signum: int, _frame: object) -> None:
        nonlocal stopping
        stopping = True
        listener.close()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        listener.bind(str(socket_path))
        os.chown(socket_path, 0, 0)
        os.chmod(socket_path, 0o600)
        listener.listen(128)
        with ThreadPoolExecutor(max_workers=256) as workers:
            while not stopping:
                try:
                    connection, _address = listener.accept()
                except OSError:
                    if stopping:
                        break
                    raise

                def handle(peer: socket.socket = connection) -> None:
                    with peer:
                        try:
                            if _peer_uid(peer) != 0:
                                raise ProductionNativeLaunchServiceError(
                                    "node event peer is not root"
                                )
                            response = _node_request(
                                _receive_line(peer),
                                arguments=arguments,
                                context=context,
                                lifecycle=lifecycle,
                                admissions=admissions,
                                admissions_lock=admissions_lock,
                                activations=activations,
                                terminals=terminals,
                            )
                            peer.sendall(response)
                        except Exception as exc:
                            _report_service_failure(
                                "ambit-native-launch-node-v01", exc
                            )

                workers.submit(handle)
    finally:
        listener.close()
        _safe_socket_cleanup(socket_path, 0)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ambit-native-launch-service-v01")
    commands = parser.add_subparsers(dest="role", required=True)
    coordinator = commands.add_parser("coordinator")
    coordinator.add_argument("--bind-address", required=True)
    coordinator.add_argument("--port", required=True, type=int)
    coordinator.add_argument("--run-registry-root", required=True, type=Path)
    coordinator.add_argument("--evidence-root", required=True, type=Path)
    coordinator.add_argument("--scontrol", required=True, type=Path)
    coordinator.add_argument("--scontrol-sha256", required=True)
    coordinator.add_argument("--address-resolver", required=True, type=Path)
    coordinator.add_argument("--address-resolver-sha256", required=True)
    coordinator.add_argument("--certificate", required=True, type=Path)
    coordinator.add_argument("--private-key", required=True, type=Path)
    coordinator.add_argument("--certificate-authority", required=True, type=Path)
    coordinator.add_argument(
        "--trusted-node-certificate", required=True, action="append"
    )
    coordinator.add_argument(
        "--authorization-timeout-seconds", default=60, type=int
    )
    node = commands.add_parser("node")
    node.add_argument("--socket", required=True, type=Path)
    node.add_argument("--coordinator-address", required=True)
    node.add_argument("--coordinator-port", required=True, type=int)
    node.add_argument("--coordinator-server-hostname", required=True)
    node.add_argument("--coordinator-certificate-sha256", required=True)
    node.add_argument("--certificate", required=True, type=Path)
    node.add_argument("--private-key", required=True, type=Path)
    node.add_argument("--certificate-authority", required=True, type=Path)
    node.add_argument("--timeout-seconds", default=65, type=int)
    node.add_argument(
        "--sensor-lifecycle-helper", required=True, type=Path
    )
    node.add_argument("--sensor-lifecycle-helper-sha256", required=True)
    node.add_argument("--sensor-lifecycle-profile", required=True, type=Path)
    node.add_argument("--sensor-lifecycle-profile-sha256", required=True)
    registration = commands.add_parser("register-run")
    registration.add_argument("--run-registry-root", required=True, type=Path)
    registration.add_argument("--run-id", required=True)
    registration.add_argument("--cluster-name", required=True)
    registration.add_argument("--execution-uid", required=True, type=int)
    registration.add_argument("--task-id", required=True)
    registration.add_argument("--task-contract-sha256", required=True)
    registration.add_argument(
        "--task-authority-contract-sha256", required=True
    )
    registration.add_argument("--workload-image-sha256", required=True)
    registration.add_argument(
        "--workload-command-argv-sha256", required=True, action="append"
    )
    registration.add_argument(
        "--apptainer-executable-sha256", required=True, action="append"
    )
    registration.add_argument("--valid-for-seconds", required=True, type=int)
    attempt_kind = registration.add_mutually_exclusive_group(required=True)
    attempt_kind.add_argument("--attempt", action="append",
        help="ordinal,nodes,ranks,cpus_per_task,total_memory_mib,time_seconds[,max_steps]")
    attempt_kind.add_argument("--attempt-envelope", action="append",
        help="ordinal,max_nodes,max_ranks,cpus_per_task,memory_per_node_mib,time_seconds,max_steps")
    verify = commands.add_parser("verify-allocation")
    verify.add_argument("--evidence-root", required=True, type=Path)
    verify.add_argument("--job-id", required=True, type=int)
    verify.add_argument("--step-number", required=True, type=int)
    return parser


def main(argv: list[str] | None = None) -> int:
    values = list(sys.argv[1:] if argv is None else argv)
    if values and values[0] in {"activate", "finalize", "register-rank"}:
        from .production_native_sensor_lifecycle_cli import main as lifecycle_main

        return lifecycle_main(values)
    if values and values[0] == "supervisor-serve":
        from .production_distributed_launch_daemon_linux_cli import (
            main as supervisor_main,
        )

        return supervisor_main(values)
    arguments = _parser().parse_args(values)
    try:
        if arguments.role == "coordinator":
            serve_coordinator(arguments)
        elif arguments.role == "node":
            serve_node(arguments)
        elif arguments.role == "verify-allocation":
            sys.stdout.buffer.write(
                verify_production_native_launch_qualification(
                    evidence_root=arguments.evidence_root,
                    job_id=arguments.job_id,
                    step_number=arguments.step_number,
                )
            )
        else:
            print(register_run(arguments))
    except (
        OSError,
        ValueError,
        ssl.SSLError,
        ProductionNativeLaunchClientError,
        ProductionNativeLaunchCoordinatorError,
        ProductionNativeLaunchCoordinatorServiceError,
        ProductionNativeSlurmAdmissionError,
        ProductionNativeLaunchServiceError,
        ProductionNativeLaunchEvidenceError,
        ProductionNativeEvidenceTransferError,
        ProductionNativeNodeLifecycleError,
        ProductionNativeLaunchQualificationError,
        ProductionNativeRunAdmissionResolverError,
        ProductionNativeRunRegistryError,
        ProductionNativeRunRegistryCliError,
    ) as exc:
        _report_service_failure("ambit-native-launch-service-v01", exc)
        return 65
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
