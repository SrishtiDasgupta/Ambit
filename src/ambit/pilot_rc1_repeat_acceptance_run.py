"""Independent replay and acceptance of three preserved pilot-spine runs."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tarfile
import tempfile
from collections import Counter
from pathlib import Path, PurePosixPath
from typing import BinaryIO

from .pilot_identity_derivation import derive_pilot_identity
from .pilot_job_graph_input_run import build_pilot_job_graph_input_from_directory
from .pilot_rc1_repeat_acceptance import (
    PilotRC1RepeatAcceptance,
    PilotRC1RepeatAcceptanceError,
    PilotRC1RunObservation,
    assess_pilot_rc1_repeats,
    encode_pilot_rc1_repeat_acceptance,
)


class PilotRC1RepeatAcceptanceRunError(RuntimeError):
    """Raised when preserved inputs cannot support an RC1-spine decision."""


_TERMINAL_PHASES = (
    "started",
    "job-verified",
    "collector-active",
    "job-released",
    "step-verified",
    "workload-released",
    "invocation-qualified",
    "workload-finished",
    "collector-sealed",
    "completed",
)
_MAX_MEMBER_BYTES = 256 * 1024 * 1024
_MAX_ARCHIVE_BYTES = 1024 * 1024 * 1024


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _json(payload: bytes, label: str) -> dict[str, object]:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PilotRC1RepeatAcceptanceRunError(f"{label} is not valid JSON") from exc
    if not isinstance(value, dict):
        raise PilotRC1RepeatAcceptanceRunError(f"{label} is not a JSON object")
    return value


def _verify_preservation(directory: Path) -> str:
    manifest = directory / "SHA256SUMS"
    if manifest.is_symlink() or not manifest.is_file():
        raise PilotRC1RepeatAcceptanceRunError("preservation SHA256SUMS is missing")
    try:
        lines = manifest.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as exc:
        raise PilotRC1RepeatAcceptanceRunError(
            "preservation SHA256SUMS cannot be read"
        ) from exc
    declared: dict[str, str] = {}
    for line in lines:
        if len(line) < 67 or line[64:66] not in ("  ", " *"):
            raise PilotRC1RepeatAcceptanceRunError(
                "preservation SHA256SUMS is malformed"
            )
        digest, name = line[:64], line[66:]
        relative = PurePosixPath(name)
        if (
            len(digest) != 64
            or any(character not in "0123456789abcdef" for character in digest)
            or relative.is_absolute()
            or ".." in relative.parts
            or name in declared
            or name == "SHA256SUMS"
        ):
            raise PilotRC1RepeatAcceptanceRunError(
                "preservation SHA256SUMS contains an unsafe entry"
            )
        declared[name] = digest
    observed = {
        path.relative_to(directory).as_posix()
        for path in directory.rglob("*")
        if path.is_file() and path.name != "SHA256SUMS"
    }
    if observed != set(declared):
        raise PilotRC1RepeatAcceptanceRunError(
            "preservation SHA256SUMS does not cover the complete directory"
        )
    for name, digest in declared.items():
        path = directory / name
        if path.is_symlink() or not path.is_file() or _file_sha256(path) != digest:
            raise PilotRC1RepeatAcceptanceRunError(
                f"preservation artifact {name} disagrees with SHA256SUMS"
            )
    return _file_sha256(manifest)


def _validated_members(
    archive: tarfile.TarFile, expected_root: str
) -> dict[str, tarfile.TarInfo]:
    result: dict[str, tarfile.TarInfo] = {}
    total = 0
    for member in archive.getmembers():
        path = PurePosixPath(member.name)
        if (
            path.is_absolute()
            or ".." in path.parts
            or not path.parts
            or path.parts[0] != expected_root
            or member.name in result
            or not (member.isdir() or member.isfile())
            or member.size < 0
            or member.size > _MAX_MEMBER_BYTES
        ):
            raise PilotRC1RepeatAcceptanceRunError(
                "archive contains an unsafe or unsupported member"
            )
        total += member.size
        if total > _MAX_ARCHIVE_BYTES:
            raise PilotRC1RepeatAcceptanceRunError("archive is too large")
        result[member.name] = member
    if not result:
        raise PilotRC1RepeatAcceptanceRunError("archive is empty")
    return result


def _member_bytes(
    archive: tarfile.TarFile,
    members: dict[str, tarfile.TarInfo],
    name: str,
) -> bytes:
    member = members.get(name)
    if member is None or not member.isfile():
        raise PilotRC1RepeatAcceptanceRunError(f"archive member is missing: {name}")
    stream: BinaryIO | None = archive.extractfile(member)
    if stream is None:
        raise PilotRC1RepeatAcceptanceRunError(f"archive member cannot be read: {name}")
    payload = stream.read(_MAX_MEMBER_BYTES + 1)
    if len(payload) != member.size or len(payload) > _MAX_MEMBER_BYTES:
        raise PilotRC1RepeatAcceptanceRunError(f"archive member is invalid: {name}")
    return payload


def _extract_validated_archive(
    archive_path: Path, expected_root: str, destination: Path
) -> Path:
    with tarfile.open(archive_path, "r:gz") as archive:
        members = _validated_members(archive, expected_root)
        for name, member in members.items():
            relative = PurePosixPath(name)
            target = destination.joinpath(*relative.parts)
            if member.isdir():
                target.mkdir(mode=0o700, parents=True, exist_ok=True)
                continue
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            payload = _member_bytes(archive, members, name)
            descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(payload)
    return destination / expected_root


def _shared_json(
    archive: tarfile.TarFile,
    members: dict[str, tarfile.TarInfo],
    run_id: str,
    relative: str,
) -> tuple[dict[str, object], bytes]:
    payload = _member_bytes(archive, members, f"{run_id}/{relative}")
    return _json(payload, relative), payload


def _artifact_bindings(
    deployment: dict[str, object],
    batch: dict[str, object],
    filesystem: dict[str, object],
) -> tuple[tuple[str, str], ...]:
    artifacts = deployment.get("artifacts")
    if not isinstance(artifacts, list):
        raise PilotRC1RepeatAcceptanceRunError("deployment artifacts are invalid")
    bindings: dict[str, str] = {}
    for raw in artifacts:
        if not isinstance(raw, dict):
            raise PilotRC1RepeatAcceptanceRunError("deployment artifact is invalid")
        role, digest = raw.get("role"), raw.get("sha256")
        if not isinstance(role, str) or not isinstance(digest, str) or role in bindings:
            raise PilotRC1RepeatAcceptanceRunError("deployment artifact binding is invalid")
        bindings[f"deployment:{role}"] = digest
    invocation = batch.get("invocation")
    if not isinstance(invocation, dict):
        raise PilotRC1RepeatAcceptanceRunError("batch invocation is invalid")
    for role, value in (
        ("batch:gate", batch.get("gate_sha256")),
        ("batch:input", batch.get("input_sha256")),
        ("batch:sif", batch.get("sif_sha256")),
        ("batch:witness", invocation.get("witness_sha256")),
        ("batch:command-argv", invocation.get("command_argv_sha256")),
        ("filesystem:collector", filesystem.get("collector_sha256")),
        ("filesystem:bpf-object", filesystem.get("bpf_object_sha256")),
        (
            "filesystem:qualification-package",
            filesystem.get("qualification_package_sha256"),
        ),
    ):
        if not isinstance(value, str):
            raise PilotRC1RepeatAcceptanceRunError(f"{role} binding is invalid")
        bindings[role] = value
    configuration = {
        "drain_interval_microseconds": filesystem.get(
            "drain_interval_microseconds"
        ),
        "qualification_run_id": filesystem.get("qualification_run_id"),
        "ring_capacity_bytes": filesystem.get("ring_capacity_bytes"),
        "scope_match": filesystem.get("scope_match"),
    }
    bindings["filesystem:configuration"] = _sha256(
        (json.dumps(configuration, sort_keys=True, separators=(",", ":")) + "\n").encode()
    )
    return tuple(sorted(bindings.items()))


def _verify_journal(evidence: Path, outcome_sha256: str) -> None:
    journal = evidence / "journal"
    paths = sorted(journal.glob("*.json"))
    expected_names = [
        f"{index:06d}-{phase}.json"
        for index, phase in enumerate(_TERMINAL_PHASES, start=1)
    ]
    if [path.name for path in paths] != expected_names:
        raise PilotRC1RepeatAcceptanceRunError("journal transition sequence is invalid")
    previous: str | None = None
    for index, (path, phase) in enumerate(zip(paths, _TERMINAL_PHASES), start=1):
        payload = path.read_bytes()
        record = _json(payload, path.name)
        if (
            record.get("phase") != phase
            or record.get("sequence_number") != index
            or record.get("failure_code") is not None
            or record.get("previous_record_sha256") != previous
        ):
            raise PilotRC1RepeatAcceptanceRunError("journal hash chain is invalid")
        previous = _sha256(payload)
    last = _json(paths[-1].read_bytes(), paths[-1].name)
    if last.get("run_outcome_sha256") != outcome_sha256:
        raise PilotRC1RepeatAcceptanceRunError("completed journal does not bind outcome")


def _require_digest_binding(
    value: dict[str, object], field: str, path: Path, label: str
) -> None:
    if value.get(field) != _file_sha256(path):
        raise PilotRC1RepeatAcceptanceRunError(f"{label} digest binding is invalid")


def _verify_completed_evidence(
    evidence: Path,
    run_id: str,
    job_id: int,
    harvest: dict[str, object],
) -> tuple[dict[str, object], dict[str, object], dict[str, object], dict[str, object]]:
    outcome_path = evidence / "run-outcome.json"
    outcome_payload = outcome_path.read_bytes()
    outcome_sha256 = _sha256(outcome_payload)
    outcome = _json(outcome_payload, "run-outcome.json")
    if (
        outcome.get("schema_version") != "ambit.pilot-harness-outcome/v0.2"
        or outcome.get("run_id") != run_id
        or outcome.get("job_id") != job_id
        or outcome.get("step_id") != f"{job_id}.0"
        or harvest.get("run_outcome_sha256") != outcome_sha256
    ):
        raise PilotRC1RepeatAcceptanceRunError("run outcome binding is invalid")
    _verify_journal(evidence, outcome_sha256)
    for field, relative, label in (
        (
            "job_verification_sha256",
            "job-verification/job-verification-manifest.json",
            "job verification",
        ),
        (
            "step_verification_sha256",
            "step-verification/step-verification-manifest.json",
            "step verification",
        ),
        (
            "workload_completion_sha256",
            "workload-completion/manifest.json",
            "workload completion",
        ),
        (
            "invocation_evidence_sha256",
            "apptainer-invocation-000001/manifest.json",
            "invocation evidence",
        ),
        (
            "collector_terminal_sha256",
            "collector-terminal-set.json",
            "collector terminal set",
        ),
    ):
        _require_digest_binding(outcome, field, evidence / relative, label)

    completion = _json(
        (evidence / "workload-completion/completion-result.json").read_bytes(),
        "completion-result.json",
    )
    task = _json(
        (evidence / "workload-completion/task-validation.json").read_bytes(),
        "task-validation.json",
    )
    if (
        completion.get("disposition") != "verified"
        or completion.get("failures") != []
        or completion.get("job_id") != job_id
        or completion.get("step_id") != f"{job_id}.0"
        or task.get("disposition") != "pass"
        or task.get("failures") != []
        or not all(
            task.get(field) is True
            for field in ("input_exact", "output_exact", "schema_valid", "values_valid")
        )
    ):
        raise PilotRC1RepeatAcceptanceRunError("task completion is not exact")

    invocation = _json(
        (evidence / "apptainer-invocation-000001/qualification.json").read_bytes(),
        "qualification.json",
    )
    if invocation.get("failures") != []:
        raise PilotRC1RepeatAcceptanceRunError("invocation contains failures")

    process = _json(
        (evidence / "collector-terminal/terminal-result.json").read_bytes(),
        "process terminal result",
    )
    process_stream = evidence / "collector-terminal/process.jsonl"
    if (
        process.get("collector_returncode") != 0
        or process.get("failures") != []
        or process.get("process_stream_sha256") != _file_sha256(process_stream)
        or process.get("process_stream_size_bytes") != process_stream.stat().st_size
        or len(process_stream.read_bytes().splitlines()) != process.get("event_count", -3) + 3
    ):
        raise PilotRC1RepeatAcceptanceRunError("process terminal evidence is invalid")

    filesystem = _json(
        (evidence / "filesystem-collector/terminal-result.json").read_bytes(),
        "filesystem terminal result",
    )
    filesystem_health = _json(
        (evidence / "filesystem-collector/collector-terminal.json").read_bytes(),
        "filesystem collector terminal",
    )
    filesystem_stream = evidence / "filesystem-collector/filesystem.jsonl"
    zero_fields = (
        "abi_records_rejected",
        "pending_misses",
        "pending_update_failures",
        "ring_reservation_failures",
        "userspace_write_failures",
    )
    event_count = filesystem.get("event_count")
    if (
        filesystem.get("collector_returncode") != 0
        or filesystem.get("failures") != []
        or filesystem.get("filesystem_stream_sha256") != _file_sha256(filesystem_stream)
        or filesystem.get("filesystem_stream_size_bytes") != filesystem_stream.stat().st_size
        or not isinstance(event_count, int)
        or len(filesystem_stream.read_bytes().splitlines()) != event_count + 3
        or filesystem_health.get("disposition") != "clean"
        or filesystem_health.get("runtime_status") != 0
        or any(filesystem_health.get(field) != 0 for field in zero_fields)
        or any(
            filesystem_health.get(field) != event_count
            for field in (
                "events_written",
                "kernel_operations_observed",
                "ring_events_submitted",
                "syscall_entries_observed",
                "syscall_exits_observed",
                "userspace_events_received",
            )
        )
    ):
        raise PilotRC1RepeatAcceptanceRunError("filesystem terminal evidence is invalid")
    return outcome, completion, task, {
        "invocation": invocation,
        "process": process,
        "filesystem": filesystem,
        "filesystem_health": filesystem_health,
    }


def _structural_signature(identity: Path, graph: object) -> tuple[tuple[str, int], ...]:
    counters: Counter[str] = Counter()
    for vertex in graph.vertices:  # type: ignore[attr-defined]
        counters[f"graph-vertex:{vertex.vertex_type.value}"] += 1
    for relationship in graph.relationships:  # type: ignore[attr-defined]
        counters[f"graph-relationship:{relationship.relationship.value}"] += 1
    scope = _json((identity / "process-scope-normalization.json").read_bytes(), "scope")
    projection = _json((identity / "task-process-projection.json").read_bytes(), "projection")
    reconciliation = _json(
        (identity / "process-parent-reconciliation.json").read_bytes(),
        "parent reconciliation",
    )
    for item in scope.get("role_counts", []):
        if not isinstance(item, dict):
            raise PilotRC1RepeatAcceptanceRunError("scope role count is invalid")
        counters[f"scope-role:{item.get('scope_role')}"] += int(item.get("event_count", -1))
    for item in projection.get("process_vertices", []):
        counters[f"process-identity:{item.get('identity_status')}"] += 1
    for item in projection.get("task_vertices", []):
        counters[f"task-classification:{item.get('classification')}"] += 1
    for item in projection.get("exec_observations", []):
        counters[
            "exec-observation:"
            f"{item.get('observation_status')}:"
            f"{item.get('endpoint_binding_status')}:"
            f"truncated={item.get('filename_truncated')}"
        ] += 1
    for item in projection.get("verified_parent_links", []):
        counters[f"verified-parent-role:{item.get('relation_role')}"] += 1
    for item in reconciliation.get("relationships", []):
        counters[f"logical-parent-support:{item.get('support_status')}"] += 1
    if any(count < 0 for count in counters.values()):
        raise PilotRC1RepeatAcceptanceRunError("structural signature is invalid")
    return tuple(sorted(counters.items()))


def _replay(evidence: Path, workspace: Path) -> tuple[str, bool, tuple[tuple[str, int], ...], tuple[str, ...]]:
    workspace.mkdir(mode=0o700, parents=True, exist_ok=False)
    outputs: list[tuple[Path, Path, object]] = []
    for ordinal in (1, 2):
        identity = workspace / f"identity-{ordinal}"
        graph_path = workspace / f"graph-input-{ordinal}.json"
        derive_pilot_identity(evidence, identity)
        graph_run = build_pilot_job_graph_input_from_directory(identity, graph_path)
        outputs.append((identity, graph_path, graph_run.graph_input))
    first_identity, first_graph_path, graph = outputs[0]
    second_identity, second_graph_path, _ = outputs[1]
    first_files = {
        path.name: path.read_bytes() for path in first_identity.iterdir() if path.is_file()
    }
    second_files = {
        path.name: path.read_bytes() for path in second_identity.iterdir() if path.is_file()
    }
    identical = (
        first_files == second_files
        and first_graph_path.read_bytes() == second_graph_path.read_bytes()
    )
    deferred = tuple(sorted(item.kind.value for item in graph.deferred))
    return (
        _file_sha256(first_graph_path),
        identical,
        _structural_signature(first_identity, graph),
        deferred,
    )


def _accounting(directory: Path, job_id: int) -> tuple[str, int]:
    path = directory / f"slurm-accounting-{job_id}.json"
    value = _json(path.read_bytes(), "Slurm accounting")
    jobs = value.get("jobs")
    if value.get("errors") != [] or value.get("warnings") != [] or not isinstance(jobs, list):
        raise PilotRC1RepeatAcceptanceRunError("Slurm accounting envelope is invalid")
    matches = [item for item in jobs if isinstance(item, dict) and item.get("job_id") == job_id]
    if len(matches) != 1:
        raise PilotRC1RepeatAcceptanceRunError("Slurm accounting job match is invalid")
    job = matches[0]
    state, exit_code = job.get("state"), job.get("exit_code")
    if not isinstance(state, dict) or not isinstance(exit_code, dict):
        raise PilotRC1RepeatAcceptanceRunError("Slurm accounting result is invalid")
    current = state.get("current")
    return_code = exit_code.get("return_code")
    if (
        not isinstance(current, list)
        or len(current) != 1
        or not isinstance(current[0], str)
        or not isinstance(return_code, dict)
        or not isinstance(return_code.get("number"), int)
    ):
        raise PilotRC1RepeatAcceptanceRunError("Slurm accounting state is invalid")
    return current[0], return_code["number"]


def observe_pilot_rc1_run(run_directory: Path, workspace: Path) -> PilotRC1RunObservation:
    """Verify one locally preserved run and replay its structural derivation twice."""

    root = Path(run_directory)
    if root.is_symlink() or not root.is_dir():
        raise PilotRC1RepeatAcceptanceRunError("run directory must be a real directory")
    run_id = root.name
    node_evidence = root / "node-evidence"
    preservation = root / "shared-run"
    preservation_sha256 = _verify_preservation(preservation)
    shared_archive = preservation / "shared-run.tar.gz"
    with tarfile.open(shared_archive, "r:gz") as archive:
        members = _validated_members(archive, run_id)
        deployment, deployment_payload = _shared_json(
            archive, members, run_id, "ansible-source/pilot-harness-deployment-plan.json"
        )
        batch, _ = _shared_json(
            archive, members, run_id, "ansible-source/pilot-batch-plan.json"
        )
        filesystem, _ = _shared_json(
            archive, members, run_id, "filesystem-channel/pilot-filesystem-channel-plan.json"
        )
    if (
        deployment.get("run_id") != run_id
        or batch.get("run_id") != run_id
        or filesystem.get("run_id") != run_id
        or filesystem.get("deployment_plan_sha256") != _sha256(deployment_payload)
        or deployment.get("nonce") != batch.get("nonce")
        or deployment.get("nonce") != filesystem.get("nonce")
    ):
        raise PilotRC1RepeatAcceptanceRunError("shared run plans disagree")

    sidecars = sorted(node_evidence.glob("*.harvest.json"))
    archives = sorted(node_evidence.glob("*.tar.gz"))
    if len(sidecars) != 16 or len(archives) != 16:
        raise PilotRC1RepeatAcceptanceRunError("exactly 16 harvested nodes are required")
    records: list[dict[str, object]] = []
    archive_by_name = {path.name: path for path in archives}
    for sidecar in sidecars:
        record = _json(sidecar.read_bytes(), sidecar.name)
        archive_name = record.get("archive_name")
        archive_path = archive_by_name.get(archive_name) if isinstance(archive_name, str) else None
        if (
            record.get("schema_version") != "ambit-pilot-harvest/v0.2"
            or record.get("run_id") != run_id
            or archive_path is None
            or record.get("archive_sha256") != _file_sha256(archive_path)
        ):
            raise PilotRC1RepeatAcceptanceRunError("harvest sidecar binding is invalid")
        records.append(record)
    if len({item.get("node_name") for item in records}) != 16:
        raise PilotRC1RepeatAcceptanceRunError("harvest node identities are not unique")
    completed = [item for item in records if item.get("terminal_phase") == "completed"]
    not_allocated = [
        item for item in records if item.get("terminal_phase") == "not-allocated"
    ]
    if (
        len(completed) != 1
        or len(not_allocated) != 15
        or completed[0].get("terminal_sequence_number") != 10
        or any(item.get("terminal_sequence_number") != 2 for item in not_allocated)
    ):
        raise PilotRC1RepeatAcceptanceRunError("cluster terminal cardinality is invalid")
    completed_record = completed[0]
    job_id = completed_record.get("job_id")
    archive_name = completed_record.get("archive_name")
    if not isinstance(job_id, int) or not isinstance(archive_name, str):
        raise PilotRC1RepeatAcceptanceRunError("completed harvest identity is invalid")
    completed_archive = archive_by_name[archive_name]

    workspace.mkdir(mode=0o700, parents=True, exist_ok=False)
    evidence = _extract_validated_archive(completed_archive, run_id, workspace / "evidence")
    outcome, completion, task, terminal = _verify_completed_evidence(
        evidence, run_id, job_id, completed_record
    )
    if outcome.get("deployment_plan_sha256") != _sha256(deployment_payload):
        raise PilotRC1RepeatAcceptanceRunError("outcome names the wrong deployment plan")
    graph_sha, replay_identical, signature, deferred = _replay(
        evidence, workspace / "replay"
    )
    accounting_state, accounting_return_code = _accounting(preservation, job_id)
    invocation = terminal["invocation"]
    process = terminal["process"]
    filesystem_terminal = terminal["filesystem"]
    filesystem_health = terminal["filesystem_health"]
    return PilotRC1RunObservation(
        run_id=run_id,
        job_id=job_id,
        nonce=str(outcome["nonce"]),
        allocated_node=str(completed_record["node_name"]),
        completed_nodes=1,
        not_allocated_nodes=15,
        archive_count=16,
        preservation_sha256=preservation_sha256,
        completed_archive_sha256=str(completed_record["archive_sha256"]),
        artifact_bindings=_artifact_bindings(deployment, batch, filesystem),
        task_input_sha256=str(task["observed_input_sha256"]),
        task_output_sha256=str(completion["task_output_sha256"]),
        invocation_disposition=str(invocation["disposition"]),
        invocation_worker_binding=str(invocation["worker_binding_status"]),
        process_disposition=str(process["disposition"]),
        process_event_count=int(process["event_count"]),
        filesystem_disposition=str(filesystem_terminal["disposition"]),
        filesystem_event_count=int(filesystem_terminal["event_count"]),
        filesystem_enriched_count=int(filesystem_health["objects_enriched"]),
        accounting_state=accounting_state,
        accounting_return_code=accounting_return_code,
        graph_input_sha256=graph_sha,
        derived_replay_identical=replay_identical,
        structural_signature=signature,
        deferred_identities=deferred,
    )


def materialize_pilot_rc1_repeat_acceptance(
    run_directories: tuple[Path, ...], output_path: Path
) -> PilotRC1RepeatAcceptance:
    """Verify three immutable run roots and atomically publish one decision."""

    destination = Path(output_path)
    if destination.exists():
        raise FileExistsError(destination)
    if not destination.parent.is_dir():
        raise FileNotFoundError(destination.parent)
    scratch = Path(tempfile.mkdtemp(prefix="ambit-rc1-acceptance."))
    try:
        os.chmod(scratch, 0o700)
        observations = tuple(
            observe_pilot_rc1_run(path, scratch / f"run-{index}")
            for index, path in enumerate(run_directories, start=1)
        )
        result = assess_pilot_rc1_repeats(observations)
        payload = encode_pilot_rc1_repeat_acceptance(result)
        descriptor = os.open(
            destination,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL,
            0o600,
        )
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        return result
    except (PilotRC1RepeatAcceptanceError, OSError, tarfile.TarError, KeyError, TypeError, ValueError) as exc:
        if isinstance(exc, (FileExistsError, FileNotFoundError, PilotRC1RepeatAcceptanceRunError)):
            raise
        raise PilotRC1RepeatAcceptanceRunError(
            "preserved runs cannot produce an acceptance result"
        ) from exc
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
