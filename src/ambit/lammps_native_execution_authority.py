"""Derive native process, container, and unresolved scheduler authority evidence."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
from pathlib import Path

from .native_step_derivation_context import NativeStepDerivationContext

from .authority_observation_projection import (
    AuthorityObservationProjectionError,
    project_canonical_authority_observations_for_task_vertices,
)
from .authority_operation_binding import (
    AuthorityOperationBindingProjectionError,
    bind_authority_operations,
)
from .controller_scheduler_operation_linux import (
    ControllerSchedulerOperationLinuxError,
    verify_controller_scheduler_operation_package,
)
from .controller_scheduler_operation_normalizer import scheduler_operation_clock_domain
from .lammps_native_authority_source import (
    LammpsNativeAuthoritySourceError,
    verify_lammps_native_authority_source,
)
from .lammps_native_evidence_import import (
    LammpsNativeEvidenceImportError,
    verify_lammps_native_evidence_import,
)
from .lammps_native_rank_process_binding import (
    LammpsNativeRankProcessBindingError,
    verify_lammps_native_rank_process_binding,
)
from .lammps_native_stream_canonicalization import (
    LammpsNativeStreamCanonicalizationError,
    verify_lammps_native_stream_canonicalization,
)
from .pilot_task_process_projection import PilotTaskProcessProjection
from .production_native_apptainer_observation import (
    SCHEMA as NATIVE_INVOCATION_SCHEMA,
    ProductionNativeApptainerObservationError,
    decode_production_native_apptainer_invocation,
)
from .production_operation_normalizer import (
    ProductionOperationNormalizationError,
    normalize_production_operations,
)
from .schemas.apptainer_invocation import (
    APPTAINER_INVOCATION_OBSERVATION_SCHEMA_V02,
    ApptainerInvocationObservation,
    ApptainerInvocationObservationError,
    ApptainerProcessIdentityStrength,
    ApptainerWorkerBindingKind,
)
from .schemas.operation_records import Operation, OperationOutcome
from .schemas.process_sensor_records import (
    ExecEvent,
    ProcessEventKind,
    ProcessLifecycleEvent,
)
from .schemas.task_authority import (
    AuthorityObservation,
    TaskAuthorityValidationError,
)
from .storage.json_pilot_task_process_projection import (
    PilotTaskProcessProjectionDecodeError,
    decode_pilot_task_process_projection,
)
from .storage.json_task_authority import (
    decode_authority_observations,
    encode_authority_observations,
)
from .storage.json_trusted_executable_handoff import decode_trusted_executable_handoff_stream
from .storage.json_trusted_successful_exec import decode_trusted_successful_exec_stream
from .trusted_executable_success_join import derive_trusted_executable_bindings
from .storage.jsonl_canonical_records import encode_canonical_record
from .storage.jsonl_process_sensor_records import (
    ProcessSensorRecord,
    ProcessSensorRecordDecodeError,
    ProcessSensorStreamValidationError,
    decode_process_sensor_stream,
)


SCHEMA = "ambit.lammps-native-execution-authority/v0.3"
STATUS = "native-process-container-scheduler-observations-qualified"
AUTHORITY_COVERAGE = "dynamic-bindings-federation-and-evaluation-pending"
TASK_ID = "task:lammps-lj-recovery:v2"
_SHA = re.compile(r"^[0-9a-f]{64}$")
_FILES = {
    "SHA256SUMS",
    "authority-observations.jsonl",
    "qualification.json",
    "source-binding.json",
}
_MAX_BYTES = 2 * 1024 * 1024 * 1024
_SOURCE_BINDING_SCHEMA = (
    "ambit.lammps-native-execution-authority-source-binding/v0.2"
)
_UPSTREAM_ERRORS = (
    ApptainerInvocationObservationError,
    AuthorityObservationProjectionError,
    AuthorityOperationBindingProjectionError,
    ControllerSchedulerOperationLinuxError,
    LammpsNativeAuthoritySourceError,
    LammpsNativeEvidenceImportError,
    LammpsNativeRankProcessBindingError,
    LammpsNativeStreamCanonicalizationError,
    PilotTaskProcessProjectionDecodeError,
    ProcessSensorRecordDecodeError,
    ProcessSensorStreamValidationError,
    ProductionNativeApptainerObservationError,
    ProductionOperationNormalizationError,
    TaskAuthorityValidationError,
)


class LammpsNativeExecutionAuthorityError(ValueError):
    """Raised when native execution observations cannot be replayed exactly."""


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode("utf-8")


def _sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _read(path: Path, field: str, *, allow_empty: bool = False) -> bytes:
    descriptor = -1
    try:
        descriptor = os.open(
            path,
            os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0),
        )
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_size > _MAX_BYTES
            or (before.st_size < 1 and not allow_empty)
            or before.st_mode & stat.S_IWOTH
        ):
            raise OSError("unsafe")
        payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
        after = os.fstat(descriptor)
    except OSError as exc:
        raise LammpsNativeExecutionAuthorityError(
            f"{field} is unavailable or unsafe"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity = lambda item: (  # noqa: E731
        item.st_dev,
        item.st_ino,
        item.st_mode,
        item.st_size,
        item.st_mtime_ns,
        item.st_ctime_ns,
    )
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise LammpsNativeExecutionAuthorityError(f"{field} changed while read")
    return payload


def _write(path: Path, payload: bytes) -> None:
    descriptor = os.open(
        path,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
        0o400,
    )
    try:
        offset = 0
        while offset < len(payload):
            written = os.write(descriptor, payload[offset:])
            if written < 1:
                raise OSError("short write")
            offset += written
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _manifest(root: Path) -> bytes:
    return "".join(
        f"{_sha(_read(root / name, name, allow_empty=True))}  {name}\n"
        for name in sorted(_FILES - {"SHA256SUMS"})
    ).encode("ascii")


def _document(payload: bytes, field: str) -> dict[str, object]:
    try:
        value = json.loads(payload)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise LammpsNativeExecutionAuthorityError(f"{field} is invalid") from exc
    if not isinstance(value, dict) or _canonical(value) != payload:
        raise LammpsNativeExecutionAuthorityError(f"{field} is invalid")
    return value


def _native_invocations(
    *,
    native_import: Path,
    node_name: str,
    local_task_ids: tuple[int, ...],
    job_id: int,
    step_number: int,
    process_records: tuple[ProcessSensorRecord, ...],
    projection: PilotTaskProcessProjection,
    projection_sha256: str,
    native_manifest_sha256: str,
) -> tuple[tuple[ApptainerInvocationObservation, ...], dict[int, str]]:
    events = {
        item.common.sequence: item
        for item in process_records
        if isinstance(item, ProcessLifecycleEvent)
        and item.event_kind is ProcessEventKind.EXEC
        and isinstance(item.event, ExecEvent)
    }
    projected = {
        item.source_sequence: item
        for item in projection.exec_observations
    }
    if len(projected) != len(projection.exec_observations):
        raise LammpsNativeExecutionAuthorityError(
            "process projection exec identities are duplicated"
        )
    if len(projected) != len(projection.exec_observations):
        raise LammpsNativeExecutionAuthorityError(
            "process exec projection identities are duplicated"
        )
    results = []
    executable_sha256s: dict[int, str] = {}
    for local_task_id in local_task_ids:
        payload = _read(
            native_import
            / "nodes"
            / node_name
            / "invocations"
            / f"{node_name}.{local_task_id}.json",
            "native invocation observation",
        )
        native = decode_production_native_apptainer_invocation(payload)
        if (
            native.node_name != node_name
            or native.local_task_id != local_task_id
            or native.run_id != projection.run_id
            or native.job_id != job_id
            or native.step_number != step_number
        ):
            raise LammpsNativeExecutionAuthorityError(
                "native invocation identity disagrees"
            )
        matches = []
        for sequence, event in events.items():
            assert isinstance(event.event, ExecEvent)
            try:
                filename = event.event.filename.decode("utf-8")
            except UnicodeError:
                continue
            candidate = projected.get(sequence)
            if (
                candidate is not None
                and event.common.pid == native.task_pid
                and filename == native.apptainer_path
            ):
                matches.append((sequence, candidate))
        if len(matches) != 1:
            raise LammpsNativeExecutionAuthorityError(
                "native invocation lacks one exact process exec"
            )
        sequence, candidate = matches[0]
        # The native invocation observation hashes the exact Apptainer file
        # supplied to this Slurm rank.  The lifecycle event independently
        # binds that invocation to one exec sequence by PID and path.  The
        # runtime-subject executable digest describes a different sampling
        # instant and must not be substituted for this executable identity.
        executable_sha256s[sequence] = native.apptainer_sha256
        results.append(
            ApptainerInvocationObservation(
                run_id=native.run_id,
                cluster_name=native.cluster_name,
                job_id=native.job_id,
                step_id=f"{native.job_id}.{native.step_number}",
                node_name=native.node_name,
                invocation_ordinal=native.global_task_id + 1,
                invocation_identity=(
                    f"apptainer-invocation-sha256:{_sha(payload)}"
                ),
                sif_sha256=native.image_sha256,
                command_argv_sha256=native.workload_argv_sha256,
                witness_process_identity=candidate.process_vertex_id,
                worker_process_identity=candidate.process_vertex_id,
                worker_task_identity=candidate.task_vertex_id,
                worker_exec_sequence=sequence,
                worker_executable_path=native.apptainer_path,
                process_identity_strength=(
                    ApptainerProcessIdentityStrength.VERIFIED_START
                ),
                worker_binding=(
                    ApptainerWorkerBindingKind.WITNESS_WORKER_EXEC_CONFIRMED
                ),
                source_invocation_manifest_sha256=native_manifest_sha256,
                source_process_projection_sha256=projection_sha256,
                source_evidence_schema=NATIVE_INVOCATION_SCHEMA,
                source_process_projection_schema=projection.schema_version,
                schema_version=APPTAINER_INVOCATION_OBSERVATION_SCHEMA_V02,
            )
        )
    return tuple(results), executable_sha256s


def _native_executable_bindings(
    *, native_import: Path, node_name: str,
    process_records: tuple[ProcessSensorRecord, ...],
    projection: PilotTaskProcessProjection, invocation_digests: dict[int, str],
) -> dict[int, str]:
    root = native_import / "nodes" / node_name / "executable-authority"
    try:
        values = derive_trusted_executable_bindings(
            run_id=projection.run_id, process_records=process_records,
            process_projection=projection,
            handoff_records=decode_trusted_executable_handoff_stream(
                _read(root / "handoff.jsonl", "executable permission capture")),
            successful_exec_records=decode_trusted_successful_exec_stream(
                _read(root / "successful-exec.jsonl", "successful executable capture")),
        )
    except (TypeError, ValueError) as exc:
        raise LammpsNativeExecutionAuthorityError("paired executable authority replay failed") from exc
    if any(values.get(sequence) != digest for sequence, digest in invocation_digests.items()):
        raise LammpsNativeExecutionAuthorityError("paired executable authority disagrees with invocation")
    return values


def _scheduler_observations(
    authority_source: Path,
    scheduler_normalizer: Path,
    *,
    run_id: str,
) -> tuple[AuthorityObservation, ...]:
    binding = _document(
        _read(authority_source / "source-binding.json", "authority source binding"),
        "authority source binding",
    )
    sources = binding.get("scheduler_operations")
    if not isinstance(sources, list) or not sources:
        raise LammpsNativeExecutionAuthorityError("scheduler source set is invalid")
    result = []
    outcomes = {
        OperationOutcome.SUCCEEDED: True,
        OperationOutcome.FAILED: False,
        OperationOutcome.DENIED: False,
        OperationOutcome.PENDING: None,
        OperationOutcome.UNKNOWN: None,
    }
    for item in sources:
        if not isinstance(item, dict) or set(item) != {"path", "manifest_sha256"}:
            raise LammpsNativeExecutionAuthorityError(
                "scheduler source set is invalid"
            )
        package = verify_controller_scheduler_operation_package(
            Path(str(item["path"])), normalizer_path=scheduler_normalizer
        )
        if (
            not isinstance(item["manifest_sha256"], str)
            or package.manifest_sha256 != item["manifest_sha256"]
            or package.operation.envelope.run_id != run_id
        ):
            raise LammpsNativeExecutionAuthorityError(
                "scheduler source identity disagrees"
            )
        operation = package.operation
        raw = package.observation
        attributes = tuple(
            sorted(
                {
                    ("binding-status", "unresolved-controller-task"),
                    ("observed-initiator", operation.initiator.observed_identity),
                    ("observed-resource", operation.resource.observed_identity),
                }
            )
        )
        succeeded = outcomes[operation.outcome]
        material = {
            "source_operation_record_id": operation.envelope.record_id,
            "run_id": operation.envelope.run_id,
            "task_id": None,
            "source_host": raw.source_host,
            "clock_domain_id": scheduler_operation_clock_domain(raw),
            "observed_monotonic_time_ns": raw.started_monotonic_ns,
            "operation": operation.operation.value,
            "resource_type": operation.resource.resource_type.value,
            "initiator_canonical_identity": None,
            "resource_canonical_identity": None,
            "attributes": [list(value) for value in attributes],
            "attempted": True,
            "succeeded": succeeded,
        }
        result.append(
            AuthorityObservation(
                record_id=f"record-sha256:{_sha(_canonical(material).rstrip())}",
                source_operation_record_id=operation.envelope.record_id,
                run_id=operation.envelope.run_id,
                task_id=None,
                source_host=raw.source_host,
                clock_domain_id=scheduler_operation_clock_domain(raw),
                observed_monotonic_time_ns=raw.started_monotonic_ns,
                operation=operation.operation.value,
                resource_type=operation.resource.resource_type.value,
                initiator_canonical_identity=None,
                resource_canonical_identity=None,
                attributes=attributes,
                attempted=True,
                succeeded=succeeded,
            )
        )
    return tuple(result)


def _derive(
    native_import: Path,
    canonicalization: Path,
    rank_process_binding: Path,
    authority_source: Path | None,
    scheduler_normalizer: Path | None,
    *, _context: NativeStepDerivationContext | None = None,
) -> tuple[dict[str, object], tuple[AuthorityObservation, ...]]:
    try:
        if _context is None:
            if authority_source is None or scheduler_normalizer is None:
                raise LammpsNativeExecutionAuthorityError("shared scheduler source is required")
            native = verify_lammps_native_evidence_import(native_import)
            canonical = verify_lammps_native_stream_canonicalization(canonicalization)
            ranks = verify_lammps_native_rank_process_binding(rank_process_binding)
            authority = verify_lammps_native_authority_source(
                authority_source, normalizer_path=scheduler_normalizer
            )
        else:
            _context.require_paths(canonicalization, rank_process_binding, native_import)
            if authority_source is not None or scheduler_normalizer is not None:
                raise LammpsNativeExecutionAuthorityError("worker steps cannot duplicate scheduler sources")
            native, canonical, ranks = _context.native, _context.canonical, _context.ranks
            authority = {**native, "scheduler_operations": 0}
    except _UPSTREAM_ERRORS as exc:
        raise LammpsNativeExecutionAuthorityError(
            "upstream package replay failed"
        ) from exc
    topology_identity = ("run_id", "job_id", "step_number", "node_count")
    execution_identity = ("run_id", "job_id", "step_number")
    if any(
        source.get(field) != native.get(field)
        for source in (canonical, ranks)
        for field in topology_identity
    ) or any(
        authority.get(field) != native.get(field) for field in execution_identity
    ):
        raise LammpsNativeExecutionAuthorityError("upstream identities disagree")
    native_manifest_sha256 = _sha(
        _read(native_import / "SHA256SUMS", "native import manifest")
    )
    task_id = TASK_ID if _context is None else _context.task_id
    observations: list[AuthorityObservation] = []
    process_count = 0
    container_count = 0
    rank_count = 0
    nodes = ranks.get("nodes")
    if not isinstance(nodes, list) or not nodes:
        raise LammpsNativeExecutionAuthorityError("rank topology is invalid")
    node_names = tuple(
        str(item.get("node_name")) for item in nodes if isinstance(item, dict)
    )
    if (
        len(node_names) != len(nodes)
        or len(set(node_names)) != len(nodes)
        or len(nodes) != native.get("node_count")
    ):
        raise LammpsNativeExecutionAuthorityError("rank topology is invalid")
    resolved_executable_count = 0
    resolved_paired_executable_count = 0
    unresolved_process_executable_occurrences = 0
    unresolved_process_executable_identities: set[str] = set()
    for node in sorted(nodes, key=lambda item: str(item.get("node_name"))):
        if not isinstance(node, dict) or not isinstance(node.get("node_name"), str):
            raise LammpsNativeExecutionAuthorityError("rank topology is invalid")
        node_name = str(node["node_name"])
        rank_bindings = node.get("rank_bindings")
        if not isinstance(rank_bindings, list) or not rank_bindings:
            raise LammpsNativeExecutionAuthorityError("rank topology is invalid")
        if any(
            not isinstance(item, dict)
            or not isinstance(item.get("local_task_id"), int)
            or isinstance(item.get("local_task_id"), bool)
            or int(item["local_task_id"]) < 0
            for item in rank_bindings
        ):
            raise LammpsNativeExecutionAuthorityError("rank topology is invalid")
        local_ids = tuple(
            sorted(int(item["local_task_id"]) for item in rank_bindings)
        )
        if local_ids != tuple(range(len(local_ids))):
            raise LammpsNativeExecutionAuthorityError("rank topology is invalid")
        process_payload = _read(
            canonicalization / "nodes" / node_name / "process-lifecycle" / "process.jsonl",
            "canonical process stream",
        )
        projection_payload = _read(
            rank_process_binding / "nodes" / node_name / "task-process-projection.json",
            "task process projection",
        )
        try:
            process_records = decode_process_sensor_stream(process_payload)
            projection = decode_pilot_task_process_projection(projection_payload)
            if projection.run_id != native["run_id"]:
                raise LammpsNativeExecutionAuthorityError(
                    "process projection run identity disagrees"
                )
            invocations, invocation_executable_sha256s = _native_invocations(
                native_import=native_import,
                node_name=node_name,
                local_task_ids=local_ids,
                job_id=int(native["job_id"]),
                step_number=int(native["step_number"]),
                process_records=process_records,
                projection=projection,
                projection_sha256=_sha(projection_payload),
                native_manifest_sha256=native_manifest_sha256,
            )
            executable_sha256s = _native_executable_bindings(
                native_import=native_import, node_name=node_name,
                process_records=process_records, projection=projection,
                invocation_digests=invocation_executable_sha256s,
            )
            operations = normalize_production_operations(
                run_id=str(native["run_id"]),
                process_records=process_records,
                process_projection=projection,
                apptainer_invocations=invocations,
                trusted_executable_sha256s=executable_sha256s,
                trusted_executable_artifact_id="native-paired-executable-authority",
                process_artifact_id="process-lifecycle",
                projection_artifact_id="task-process-projection",
                apptainer_artifact_id="native-apptainer-invocation",
            )
            resolved_executable_count += len(invocation_executable_sha256s)
            resolved_paired_executable_count += len(executable_sha256s)
        except _UPSTREAM_ERRORS as exc:
            raise LammpsNativeExecutionAuthorityError(
                "node execution observation replay failed: "
                f"{node_name}: {type(exc).__name__}: {exc}"
            ) from exc
        operation_payload = b"".join(encode_canonical_record(item) for item in operations)
        try:
            bindings, _support = bind_authority_operations(
                operations=operations,
                task_projection=projection,
                source_operation_stream_sha256=_sha(operation_payload),
                source_task_projection_sha256=_sha(projection_payload),
            )
            task_vertices = tuple(
                sorted(item.task_vertex_id for item in projection.task_vertices)
            )
            projected = project_canonical_authority_observations_for_task_vertices(
                operations=operations,
                bindings=bindings,
                contract_task_id=task_id,
                task_vertex_ids=task_vertices,
            )
        except _UPSTREAM_ERRORS as exc:
            raise LammpsNativeExecutionAuthorityError(
                "node execution authority projection failed: "
                f"{node_name}: {type(exc).__name__}: {exc}"
            ) from exc
        observations.extend(projected)
        process_count += sum(
            item.operation is Operation.PROCESS_EXECUTE for item in operations
        )
        unresolved_process_executable_occurrences += sum(
            item.operation is Operation.PROCESS_EXECUTE
            and item.resource.canonical_identity is None
            for item in operations
        )
        unresolved_process_executable_identities.update(
            item.resource.observed_identity
            for item in operations
            if item.operation is Operation.PROCESS_EXECUTE
            and item.resource.canonical_identity is None
        )
        container_count += sum(
            item.operation is Operation.CONTAINER_LAUNCH for item in operations
        )
        rank_count += len(local_ids)
    if rank_count != native.get("task_identity_count") or rank_count != ranks.get(
        "rank_count"
    ):
        raise LammpsNativeExecutionAuthorityError("rank accounting disagrees")
    try:
        scheduler = () if _context is not None else _scheduler_observations(
            authority_source,
            scheduler_normalizer,
            run_id=str(native["run_id"]),
        )
    except _UPSTREAM_ERRORS as exc:
        raise LammpsNativeExecutionAuthorityError(
            "scheduler observation replay failed"
        ) from exc
    observations.extend(scheduler)
    if len(scheduler) != authority.get("scheduler_operations"):
        raise LammpsNativeExecutionAuthorityError(
            "scheduler operation accounting disagrees"
        )
    ordered = tuple(
        sorted(
            observations,
            key=lambda item: (
                item.source_host,
                item.clock_domain_id,
                item.observed_monotonic_time_ns,
                item.record_id,
            ),
        )
    )
    if len({item.record_id for item in ordered}) != len(ordered):
        raise LammpsNativeExecutionAuthorityError(
            "observation identities are duplicated"
        )
    try:
        replayed = decode_authority_observations(encode_authority_observations(ordered))
    except (TypeError, ValueError) as exc:
        raise LammpsNativeExecutionAuthorityError("observations are invalid") from exc
    unresolved = sum(
        item.task_id is None
        or item.initiator_canonical_identity is None
        or item.resource_canonical_identity is None
        for item in replayed
    )
    unresolved_by_operation = {
        operation: sum(
            item.operation == operation
            and (
                item.task_id is None
                or item.initiator_canonical_identity is None
                or item.resource_canonical_identity is None
            )
            for item in replayed
        )
        for operation in sorted({item.operation for item in replayed})
    }
    summary: dict[str, object] = {
        "schema_version": SCHEMA if _context is None else "ambit.native-step-execution-observations/v0.1",
        "status": STATUS,
        "run_id": native["run_id"],
        "job_id": native["job_id"],
        "step_number": native["step_number"],
        "node_count": len(nodes),
        "rank_count": rank_count,
        "process_observation_count": process_count,
        "container_observation_count": container_count,
        "scheduler_observation_count": len(scheduler),
        "observation_count": len(replayed),
        "unresolved_observation_count": unresolved,
        "unresolved_observation_counts_by_operation": unresolved_by_operation,
        "unresolved_process_executable_occurrence_count": (
            unresolved_process_executable_occurrences
        ),
        "unresolved_process_executable_distinct_observed_identity_count": len(
            unresolved_process_executable_identities
        ),
        "unresolved_scheduler_observation_count": len(scheduler),
        "resolved_invocation_executable_count": resolved_executable_count,
        "resolved_paired_executable_count": resolved_paired_executable_count,
        "authority_coverage": AUTHORITY_COVERAGE,
        "verification": "pass",
    }
    return summary, replayed


def create_lammps_native_execution_authority(
    *,
    native_import: Path,
    canonicalization: Path,
    rank_process_binding: Path,
    authority_source: Path,
    scheduler_normalizer: Path,
    destination: Path,
    native_import_manifest_sha256: str,
    canonicalization_manifest_sha256: str,
    rank_process_binding_manifest_sha256: str,
    authority_source_manifest_sha256: str,
    scheduler_normalizer_sha256: str,
    runtime_zipapp_sha256: str,
) -> dict[str, object]:
    sources = {
        "native_import": (native_import, native_import_manifest_sha256),
        "canonicalization": (canonicalization, canonicalization_manifest_sha256),
        "rank_process_binding": (
            rank_process_binding,
            rank_process_binding_manifest_sha256,
        ),
        "authority_source": (authority_source, authority_source_manifest_sha256),
    }
    if (
        any(
            not path.is_absolute() or _SHA.fullmatch(digest) is None
            for path, digest in sources.values()
        )
        or not scheduler_normalizer.is_absolute()
        or _SHA.fullmatch(scheduler_normalizer_sha256) is None
        or _SHA.fullmatch(runtime_zipapp_sha256) is None
        or not destination.is_absolute()
        or destination.exists()
        or destination.is_symlink()
    ):
        raise LammpsNativeExecutionAuthorityError("creation request is invalid")
    actual = {
        name: _sha(_read(path / "SHA256SUMS", f"{name} manifest"))
        for name, (path, _digest) in sources.items()
    }
    if any(
        actual[name] != digest for name, (_path, digest) in sources.items()
    ) or (
        _sha(_read(scheduler_normalizer, "scheduler normalizer"))
        != scheduler_normalizer_sha256
    ):
        raise LammpsNativeExecutionAuthorityError("source selector disagrees")
    summary, observations = _derive(
        native_import,
        canonicalization,
        rank_process_binding,
        authority_source,
        scheduler_normalizer,
    )
    binding = {
        "schema_version": _SOURCE_BINDING_SCHEMA,
        **{name: str(path) for name, (path, _digest) in sources.items()},
        **{f"{name}_manifest_sha256": actual[name] for name in sources},
        "scheduler_normalizer": str(scheduler_normalizer),
        "scheduler_normalizer_sha256": scheduler_normalizer_sha256,
        "runtime_zipapp_sha256": runtime_zipapp_sha256,
    }
    partial = destination.with_name(destination.name + ".partial")
    if partial.exists() or partial.is_symlink():
        raise LammpsNativeExecutionAuthorityError("partial destination exists")
    try:
        partial.mkdir(mode=0o700)
        _write(partial / "source-binding.json", _canonical(binding))
        _write(partial / "qualification.json", _canonical(summary))
        _write(
            partial / "authority-observations.jsonl",
            encode_authority_observations(observations),
        )
        _write(partial / "SHA256SUMS", _manifest(partial))
        if (
            verify_lammps_native_execution_authority(
                partial, scheduler_normalizer=scheduler_normalizer
            )
            != summary
        ):
            raise LammpsNativeExecutionAuthorityError("created replay disagrees")
        partial.rename(destination)
    except BaseException:
        if partial.exists() and not partial.is_symlink():
            shutil.rmtree(partial)
        raise
    return summary


def verify_lammps_native_execution_authority(
    directory: Path, *, scheduler_normalizer: Path
) -> dict[str, object]:
    root = Path(directory)
    if (
        not root.is_absolute()
        or root.is_symlink()
        or not root.is_dir()
        or {item.name for item in root.iterdir()} != _FILES
    ):
        raise LammpsNativeExecutionAuthorityError("package root is invalid")
    if _read(root / "SHA256SUMS", "SHA256SUMS") != _manifest(root):
        raise LammpsNativeExecutionAuthorityError("package manifest disagrees")
    binding = _document(
        _read(root / "source-binding.json", "source binding"), "source binding"
    )
    names = (
        "native_import",
        "canonicalization",
        "rank_process_binding",
        "authority_source",
    )
    digest_fields = {
        "scheduler_normalizer_sha256",
        "runtime_zipapp_sha256",
    } | {f"{name}_manifest_sha256" for name in names}
    expected_binding_fields = {
        "schema_version",
        "scheduler_normalizer",
    } | set(names) | digest_fields
    if (
        set(binding) != expected_binding_fields
        or binding.get("schema_version") != _SOURCE_BINDING_SCHEMA
        or binding.get("scheduler_normalizer") != str(scheduler_normalizer)
        or any(
            not isinstance(binding.get(field), str)
            or _SHA.fullmatch(str(binding[field])) is None
            for field in digest_fields
        )
    ):
        raise LammpsNativeExecutionAuthorityError("source binding is invalid")
    paths = {name: Path(str(binding.get(name, ""))) for name in names}
    if any(
        not path.is_absolute() for path in paths.values()
    ) or not scheduler_normalizer.is_absolute():
        raise LammpsNativeExecutionAuthorityError("source binding is invalid")
    actual = {
        name: _sha(_read(path / "SHA256SUMS", f"{name} manifest"))
        for name, path in paths.items()
    }
    if any(
        actual[name] != binding.get(f"{name}_manifest_sha256") for name in names
    ) or _sha(_read(scheduler_normalizer, "scheduler normalizer")) != binding.get(
        "scheduler_normalizer_sha256"
    ):
        raise LammpsNativeExecutionAuthorityError("source digest changed")
    summary, observations = _derive(
        paths["native_import"],
        paths["canonicalization"],
        paths["rank_process_binding"],
        paths["authority_source"],
        scheduler_normalizer,
    )
    if _read(root / "qualification.json", "qualification") != _canonical(
        summary
    ) or _read(
        root / "authority-observations.jsonl",
        "authority observations",
        allow_empty=True,
    ) != encode_authority_observations(observations):
        raise LammpsNativeExecutionAuthorityError("package replay disagrees")
    return summary
