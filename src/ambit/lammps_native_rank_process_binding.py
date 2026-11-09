"""Bind preregistered Slurm ranks to canonical native process lifetimes."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
from collections import Counter
from pathlib import Path, PurePosixPath

from .lammps_native_evidence_import import verify_lammps_native_evidence_import
from .lammps_native_stream_canonicalization import (
    verify_lammps_native_stream_canonicalization,
)
from .pilot_process_scope_normalizer import (
    PilotProcessScopeNormalization,
    ProcessScopeEventAttribution,
    ProcessScopeRole,
    ProcessScopeRoleCount,
)
from .pilot_task_ancestry_normalizer import (
    VerifiedProcessAnchor,
    normalize_pilot_task_ancestry,
)
from .pilot_task_process_projection import (
    ProjectionIdentityStatus,
    project_pilot_tasks_and_processes,
)
from .production_native_authority_binding_inputs import (
    NativeIdentityEvidence,
    encode_native_identity_evidence_set,
)
from .schemas.dynamic_authority_bindings import (
    BindingResolutionPhase,
    BindingValueProjection,
)
from .schemas.process_sensor_records import (
    ProcessLifecycleEvent,
    ProcessSensorContext,
    ProcessSensorScopeMatch,
    ProcessSensorScopeType,
)
from .storage.json_pilot_task_ancestry import encode_pilot_task_ancestry
from .storage.json_pilot_task_process_projection import (
    encode_pilot_task_process_projection,
)
from .storage.json_production_runtime_subject import (
    ProductionRuntimeSubjectDecodeError,
    decode_production_runtime_subject,
)
from .storage.jsonl_process_sensor_records import (
    decode_process_sensor_record_line,
    validate_process_sensor_stream,
)


SCHEMA = "ambit.lammps-native-rank-process-binding/v0.2"
STATUS = "native-rank-processes-bound-applicability-pending"
_SHA = re.compile(r"^[0-9a-f]{64}$")
_MAX_BYTES = 2 * 1024 * 1024 * 1024
_NATIVE_LAUNCHER_TRUST_DOMAIN = "trusted-native-launcher"


class LammpsNativeRankProcessBindingError(ValueError):
    """Raised when an exact rank/process join cannot be established."""


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode()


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
        ):
            raise OSError("unsafe")
        payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
        after = os.fstat(descriptor)
    except OSError as exc:
        raise LammpsNativeRankProcessBindingError(
            f"{field} is unavailable or unsafe"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity = lambda item: (
        item.st_dev,
        item.st_ino,
        item.st_size,
        item.st_mtime_ns,
        item.st_ctime_ns,
    )
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise LammpsNativeRankProcessBindingError(f"{field} changed while read")
    return payload


def _document(payload: bytes, field: str) -> dict[str, object]:
    try:
        value = json.loads(payload)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise LammpsNativeRankProcessBindingError(f"{field} is invalid") from exc
    if not isinstance(value, dict) or _canonical(value) != payload:
        raise LammpsNativeRankProcessBindingError(f"{field} is noncanonical")
    return value


def _write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    descriptor = os.open(
        path,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
        0o400,
    )
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())


def _manifest(root: Path) -> bytes:
    lines = []
    for path in sorted(root.rglob("*")):
        metadata = path.lstat()
        if stat.S_ISLNK(metadata.st_mode):
            raise LammpsNativeRankProcessBindingError("binding contains a symlink")
        if stat.S_ISREG(metadata.st_mode):
            name = path.relative_to(root).as_posix()
            if name != "SHA256SUMS":
                lines.append(f"{_sha(_read(path, name, allow_empty=True))}  {name}\n")
        elif not stat.S_ISDIR(metadata.st_mode):
            raise LammpsNativeRankProcessBindingError(
                "binding contains a special file"
            )
    return "".join(lines).encode("ascii")


def _native_identity_evidence(index: dict[str, object]) -> bytes:
    """Project the workload-specific rank join into the generic identity schema."""

    nodes = index.get("nodes")
    run_id = index.get("run_id")
    if not isinstance(nodes, list) or not isinstance(run_id, str) or not run_id:
        raise LammpsNativeRankProcessBindingError(
            "binding index cannot produce native identity evidence"
        )
    identities: list[str] = []
    for node in nodes:
        if not isinstance(node, dict) or not isinstance(
            node.get("rank_bindings"), list
        ):
            raise LammpsNativeRankProcessBindingError(
                "binding index cannot produce native identity evidence"
            )
        for binding in node["rank_bindings"]:
            identity = (
                binding.get("process_vertex_id")
                if isinstance(binding, dict)
                else None
            )
            if not isinstance(identity, str) or not identity:
                raise LammpsNativeRankProcessBindingError(
                    "binding index cannot produce native identity evidence"
                )
            identities.append(identity)
    canonical_identities = tuple(sorted(set(identities)))
    if (
        not canonical_identities
        or len(canonical_identities) != len(identities)
        or len(canonical_identities) != index.get("rank_count")
    ):
        raise LammpsNativeRankProcessBindingError(
            "rank process identities are not one-to-one"
        )
    index_payload = _canonical(index)
    return encode_native_identity_evidence_set(
        (
            NativeIdentityEvidence(
                projection=BindingValueProjection.RUNTIME_PROCESS_IDENTITIES,
                canonical_identities=canonical_identities,
                source_artifact_id=f"native-rank-process-binding:{run_id}",
                source_sha256=_sha(index_payload),
                trust_domain=_NATIVE_LAUNCHER_TRUST_DOMAIN,
                resolution_phase=BindingResolutionPhase.PRE_EXECUTION,
            ),
        )
    )


def _parse_manifest(payload: bytes) -> dict[str, str]:
    result: dict[str, str] = {}
    try:
        lines = payload.decode("ascii").splitlines()
    except UnicodeError as exc:
        raise LammpsNativeRankProcessBindingError("outer manifest is invalid") from exc
    for line in lines:
        fields = line.split("  ", 1)
        if (
            len(fields) != 2
            or _SHA.fullmatch(fields[0]) is None
            or not fields[1]
            or fields[1].startswith("/")
            or ".." in Path(fields[1]).parts
            or fields[1] in result
        ):
            raise LammpsNativeRankProcessBindingError("outer manifest is invalid")
        result[fields[1]] = fields[0]
    if not result:
        raise LammpsNativeRankProcessBindingError("outer manifest is empty")
    return result


def _records(payload: bytes):
    try:
        decoded = []
        for number, line in enumerate(payload.splitlines(), 1):
            if not line.strip():
                raise ValueError(f"blank line {number}")
            decoded.append(decode_process_sensor_record_line(line))
        return validate_process_sensor_stream(decoded)
    except ValueError as exc:
        raise LammpsNativeRankProcessBindingError(
            "canonical process stream is invalid"
        ) from exc


def _job_root_cgroup_path(cgroup_path: str, job_id: int) -> str:
    path = PurePosixPath(cgroup_path)
    marker = f"job_{job_id}"
    indices = [index for index, part in enumerate(path.parts) if part == marker]
    if (
        not path.is_absolute()
        or cgroup_path != path.as_posix()
        or len(indices) != 1
        or ".." in path.parts
    ):
        raise LammpsNativeRankProcessBindingError(
            "rank subject and canonical process stream disagree"
        )
    return PurePosixPath(*path.parts[: indices[0] + 1]).as_posix()


def _derive_node(
    *,
    run_id: str,
    job_id: int,
    step_number: int,
    node_name: str,
    local_task_ids: tuple[int, ...],
    native_import: Path,
    canonicalization: Path,
) -> tuple[bytes, bytes, dict[str, object]]:
    process_payload = _read(
        canonicalization / "nodes" / node_name / "process-lifecycle" / "process.jsonl",
        "canonical process stream",
    )
    records = _records(process_payload)
    context = records[0]
    if not isinstance(context, ProcessSensorContext):
        raise LammpsNativeRankProcessBindingError("process stream lacks context")
    subjects = []
    anchors = []
    rank_cgroup_ids: set[int] = set()
    for local_task_id in local_task_ids:
        payload = _read(
            native_import / "nodes" / node_name / "subjects"
            / f"{node_name}.{local_task_id}.json",
            "rank runtime subject",
        )
        try:
            subject = decode_production_runtime_subject(payload)
        except ProductionRuntimeSubjectDecodeError as exc:
            raise LammpsNativeRankProcessBindingError(
                "rank runtime subject is invalid"
            ) from exc
        job_root = _job_root_cgroup_path(subject.cgroup_path, job_id)
        if (
            subject.run_id != run_id
            or subject.job_id != job_id
            or subject.step_id != f"{job_id}.{step_number}"
            or subject.node_name != node_name
            or subject.pid != subject.tgid
            or context.cluster_name != subject.cluster_name
            or context.node_name != subject.node_name
            or context.boot_id != subject.boot_id
            or context.scope_type is not ProcessSensorScopeType.CGROUP_V2
            or context.scope_match is not ProcessSensorScopeMatch.TARGET_AND_DESCENDANTS
            or context.target_cgroup_path != f"/sys/fs/cgroup{job_root}"
        ):
            raise LammpsNativeRankProcessBindingError(
                "rank subject and canonical process stream disagree"
            )
        rank_cgroup_ids.add(subject.cgroup_id)
        subjects.append((local_task_id, subject, _sha(payload)))
        anchors.append(
            VerifiedProcessAnchor(
                pid=subject.tgid,
                process_start_ticks=subject.process_start_ticks,
                cgroup_id=subject.cgroup_id,
                anchor_role=f"slurm-local-task-{local_task_id}",
            )
        )
    events = tuple(item for item in records if isinstance(item, ProcessLifecycleEvent))
    attributed = tuple(
        ProcessScopeEventAttribution(
            source_sequence=item.common.sequence,
            event_kind=item.event_kind,
            cgroup_id=item.common.cgroup_id,
            pid=item.common.pid,
            tgid=item.common.tgid,
            uid=item.common.uid,
            gid=item.common.gid,
            scope_role=(
                ProcessScopeRole.VERIFIED_WORKLOAD_STEP
                if item.common.cgroup_id in rank_cgroup_ids
                else ProcessScopeRole.UNRESOLVED_JOB_DESCENDANT
            ),
        )
        for item in events
    )
    counts = Counter(item.scope_role for item in attributed)
    process_sha = _sha(process_payload)
    scope = PilotProcessScopeNormalization(
        run_id=run_id,
        job_id=job_id,
        step_id=f"{job_id}.{step_number}",
        sensor_instance_id=context.sensor_instance_id,
        process_stream_sha256=process_sha,
        job_verification_sha256=process_sha,
        step_verification_sha256=process_sha,
        event_count=len(attributed),
        role_counts=tuple(
            ProcessScopeRoleCount(role, counts[role]) for role in ProcessScopeRole
        ),
        events=attributed,
    )
    try:
        ancestry = normalize_pilot_task_ancestry(
            boot_id=context.boot_id,
            records=records,
            scope_normalization=scope,
            verified_anchors=tuple(anchors),
        )
        ancestry_payload = encode_pilot_task_ancestry(ancestry)
        projection = project_pilot_tasks_and_processes(
            ancestry=ancestry,
            source_task_ancestry_sha256=_sha(ancestry_payload),
        )
        projection_payload = encode_pilot_task_process_projection(projection)
    except (TypeError, ValueError) as exc:
        raise LammpsNativeRankProcessBindingError(
            "rank/process projection could not be derived"
        ) from exc
    vertices = {item.tgid: item for item in projection.process_vertices}
    rank_bindings = []
    for local_task_id, subject, subject_sha in subjects:
        vertex = vertices.get(subject.tgid)
        expected_identity = (
            f"linux-process:{subject.boot_id}:{subject.tgid}:start:"
            f"{subject.process_start_ticks}"
        )
        if (
            vertex is None
            or vertex.process_vertex_id != expected_identity
            or vertex.identity_status is not ProjectionIdentityStatus.VERIFIED_START
            or vertex.process_vertex_id not in projection.strong_process_candidates
        ):
            raise LammpsNativeRankProcessBindingError(
                "a preregistered rank lacks one strong process identity"
            )
        rank_bindings.append(
            {
                "local_task_id": local_task_id,
                "pid": subject.pid,
                "process_start_ticks": subject.process_start_ticks,
                "process_vertex_id": vertex.process_vertex_id,
                "runtime_subject_sha256": subject_sha,
            }
        )
    result: dict[str, object] = {
        "node_name": node_name,
        "boot_id": context.boot_id,
        "process_stream_sha256": process_sha,
        "event_count": len(events),
        "rank_count": len(rank_bindings),
        "rank_bindings": rank_bindings,
        "task_ancestry_sha256": _sha(ancestry_payload),
        "task_process_projection_sha256": _sha(projection_payload),
        "strong_process_candidate_count": len(projection.strong_process_candidates),
        "verification": "pass",
    }
    return ancestry_payload, projection_payload, result


def _source_roots(
    native_import: Path,
    native_import_manifest_sha256: str,
    canonicalization: Path,
    canonicalization_manifest_sha256: str,
) -> tuple[dict[str, object], dict[str, object]]:
    if (
        not native_import.is_absolute()
        or not canonicalization.is_absolute()
        or _SHA.fullmatch(native_import_manifest_sha256) is None
        or _SHA.fullmatch(canonicalization_manifest_sha256) is None
        or _sha(_read(native_import / "SHA256SUMS", "native import manifest"))
        != native_import_manifest_sha256
        or _sha(_read(canonicalization / "SHA256SUMS", "canonicalization manifest"))
        != canonicalization_manifest_sha256
    ):
        raise LammpsNativeRankProcessBindingError("source binding disagrees")
    imported = verify_lammps_native_evidence_import(native_import)
    canonical = verify_lammps_native_stream_canonicalization(canonicalization)
    source = _document(
        _read(canonicalization / "source-binding.json", "canonical source binding"),
        "canonical source binding",
    )
    if (
        source.get("native_import") != str(native_import)
        or source.get("native_import_manifest_sha256")
        != native_import_manifest_sha256
        or canonical.get("run_id") != imported.get("run_id")
        or canonical.get("job_id") != imported.get("job_id")
        or canonical.get("step_number") != imported.get("step_number")
    ):
        raise LammpsNativeRankProcessBindingError("source identities disagree")
    return imported, canonical


def create_lammps_native_rank_process_binding(
    *,
    native_import: Path,
    expected_native_import_manifest_sha256: str,
    canonicalization: Path,
    expected_canonicalization_manifest_sha256: str,
    runtime_zipapp_sha256: str,
    destination: Path,
) -> dict[str, object]:
    """Create a sealed, replayable binding from every rank to one process."""

    source = Path(native_import)
    canonical_root = Path(canonicalization)
    output = Path(destination)
    partial = output.with_name(output.name + ".partial")
    if (
        not output.is_absolute()
        or _SHA.fullmatch(runtime_zipapp_sha256) is None
        or output.exists()
        or output.is_symlink()
        or partial.exists()
        or partial.is_symlink()
        or not output.parent.is_dir()
        or output.parent.is_symlink()
    ):
        raise LammpsNativeRankProcessBindingError("binding request is invalid")
    imported, _canonical_index = _source_roots(
        source,
        expected_native_import_manifest_sha256,
        canonical_root,
        expected_canonicalization_manifest_sha256,
    )
    nodes = imported.get("nodes")
    if not isinstance(nodes, list) or not nodes:
        raise LammpsNativeRankProcessBindingError("native import nodes are invalid")
    try:
        partial.mkdir(mode=0o700)
        node_results = []
        for node in nodes:
            if not isinstance(node, dict):
                raise LammpsNativeRankProcessBindingError("native import node is invalid")
            node_name = node.get("node_name")
            local_ids = node.get("local_task_ids")
            if (
                not isinstance(node_name, str)
                or not isinstance(local_ids, list)
                or not local_ids
                or any(isinstance(item, bool) or not isinstance(item, int) for item in local_ids)
            ):
                raise LammpsNativeRankProcessBindingError("rank identities are invalid")
            ancestry, projection, result = _derive_node(
                run_id=str(imported["run_id"]),
                job_id=int(imported["job_id"]),
                step_number=int(imported["step_number"]),
                node_name=node_name,
                local_task_ids=tuple(local_ids),
                native_import=source,
                canonicalization=canonical_root,
            )
            _write(partial / "nodes" / node_name / "task-ancestry.json", ancestry)
            _write(
                partial / "nodes" / node_name / "task-process-projection.json",
                projection,
            )
            node_results.append(result)
        source_binding = {
            "schema_version": "ambit.lammps-native-rank-process-source-binding/v0.2",
            "native_import": str(source),
            "native_import_manifest_sha256": expected_native_import_manifest_sha256,
            "canonicalization": str(canonical_root),
            "canonicalization_manifest_sha256": (
                expected_canonicalization_manifest_sha256
            ),
            "runtime_zipapp_sha256": runtime_zipapp_sha256,
        }
        index: dict[str, object] = {
            "schema_version": SCHEMA,
            "status": STATUS,
            "run_id": imported["run_id"],
            "job_id": imported["job_id"],
            "step_number": imported["step_number"],
            "node_count": len(node_results),
            "rank_count": sum(int(item["rank_count"]) for item in node_results),
            "nodes": node_results,
            "authority_coverage": "resource-and-invocation-applicability-pending",
            "verification": "pass",
        }
        _write(partial / "source-binding.json", _canonical(source_binding))
        _write(partial / "rank-process-binding-index.json", _canonical(index))
        _write(
            partial / "native-identity-evidence.json",
            _native_identity_evidence(index),
        )
        _write(partial / "SHA256SUMS", _manifest(partial))
        if verify_lammps_native_rank_process_binding(partial) != index:
            raise LammpsNativeRankProcessBindingError("created replay disagrees")
        partial.rename(output)
        return index
    except Exception:
        if partial.exists() and not partial.is_symlink():
            shutil.rmtree(partial)
        raise


def verify_lammps_native_rank_process_binding(directory: Path) -> dict[str, object]:
    """Replay every source and derived rank/process identity."""

    root = Path(directory)
    bindings = _parse_manifest(_read(root / "SHA256SUMS", "outer manifest"))
    observed = {
        item.relative_to(root).as_posix()
        for item in root.rglob("*")
        if item.is_file() and item.name != "SHA256SUMS"
    }
    if set(bindings) != observed:
        raise LammpsNativeRankProcessBindingError("outer manifest membership disagrees")
    for name, digest in bindings.items():
        if _sha(_read(root / name, name, allow_empty=True)) != digest:
            raise LammpsNativeRankProcessBindingError("outer manifest digest disagrees")
    source_binding = _document(
        _read(root / "source-binding.json", "source binding"), "source binding"
    )
    if (
        source_binding.get("schema_version")
        != "ambit.lammps-native-rank-process-source-binding/v0.2"
        or _SHA.fullmatch(str(source_binding.get("runtime_zipapp_sha256"))) is None
    ):
        raise LammpsNativeRankProcessBindingError("source binding is invalid")
    native_import = Path(str(source_binding.get("native_import")))
    canonicalization = Path(str(source_binding.get("canonicalization")))
    imported, _canonical_index = _source_roots(
        native_import,
        str(source_binding.get("native_import_manifest_sha256")),
        canonicalization,
        str(source_binding.get("canonicalization_manifest_sha256")),
    )
    index = _document(
        _read(root / "rank-process-binding-index.json", "binding index"),
        "binding index",
    )
    identity_evidence = _read(
        root / "native-identity-evidence.json", "native identity evidence"
    )
    nodes = imported.get("nodes")
    if (
        index.get("schema_version") != SCHEMA
        or index.get("status") != STATUS
        or index.get("run_id") != imported.get("run_id")
        or index.get("job_id") != imported.get("job_id")
        or index.get("step_number") != imported.get("step_number")
        or index.get("authority_coverage")
        != "resource-and-invocation-applicability-pending"
        or index.get("verification") != "pass"
        or not isinstance(nodes, list)
        or not isinstance(index.get("nodes"), list)
    ):
        raise LammpsNativeRankProcessBindingError("binding index is invalid")
    replayed = []
    for node in nodes:
        if not isinstance(node, dict):
            raise LammpsNativeRankProcessBindingError("native import node is invalid")
        node_name = str(node.get("node_name"))
        local_ids = node.get("local_task_ids")
        if not isinstance(local_ids, list):
            raise LammpsNativeRankProcessBindingError("rank identities are invalid")
        ancestry, projection, result = _derive_node(
            run_id=str(imported["run_id"]),
            job_id=int(imported["job_id"]),
            step_number=int(imported["step_number"]),
            node_name=node_name,
            local_task_ids=tuple(local_ids),
            native_import=native_import,
            canonicalization=canonicalization,
        )
        if (
            _read(root / "nodes" / node_name / "task-ancestry.json", "task ancestry")
            != ancestry
            or _read(
                root / "nodes" / node_name / "task-process-projection.json",
                "task/process projection",
            )
            != projection
        ):
            raise LammpsNativeRankProcessBindingError("derived process identity disagrees")
        replayed.append(result)
    if (
        replayed != index["nodes"]
        or index.get("node_count") != len(replayed)
        or index.get("rank_count")
        != sum(int(item["rank_count"]) for item in replayed)
    ):
        raise LammpsNativeRankProcessBindingError("binding replay disagrees")
    if identity_evidence != _native_identity_evidence(index):
        raise LammpsNativeRankProcessBindingError(
            "native identity evidence replay disagrees"
        )
    return index
