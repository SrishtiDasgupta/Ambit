"""Source-bound projection of one verified Apptainer invocation.

The projection joins two independently produced evidence sets: root-qualified
invocation evidence and the eBPF-derived task/process projection.  It never
identifies a container from a PID, path, or command name alone.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Mapping

from .pilot_apptainer_invocation import hash_command_argv
from .pilot_task_process_projection import (
    PilotTaskProcessProjection,
    ProjectionEndpointBindingStatus,
    ProjectionIdentityStatus,
)
from .storage.json_pilot_task_process_projection import (
    encode_pilot_task_process_projection,
)


PILOT_APPTAINER_INVOCATION_PROJECTION_SCHEMA_V01 = (
    "ambit.pilot-apptainer-invocation-projection/v0.1"
)
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_INVOCATION_ID = re.compile(r"^apptainer-invocation-sha256:[0-9a-f]{64}$")
_PROCESS_ID = re.compile(
    r"^linux-process:(?P<boot>[^:]+):(?P<pid>[1-9][0-9]*):start:"
    r"(?P<start>[1-9][0-9]*)$"
)
_FORK_PROCESS_ID = re.compile(
    r"^linux-process:(?P<boot>[^:]+):(?P<pid>[1-9][0-9]*):fork:"
    r"(?P<sequence>[1-9][0-9]*)$"
)


class PilotApptainerInvocationProjectionError(ValueError):
    """Raised when sealed sources cannot support one invocation projection."""


def _text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value:
        raise PilotApptainerInvocationProjectionError(f"{field} must be non-empty")
    return value


def _positive(value: object, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise PilotApptainerInvocationProjectionError(f"{field} must be positive")
    return value


def _digest(value: object, field: str) -> str:
    if not isinstance(value, str) or not _SHA256.fullmatch(value):
        raise PilotApptainerInvocationProjectionError(
            f"{field} must be a lowercase SHA-256 digest"
        )
    return value


def _canonical(value: Mapping[str, object]) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode()


def _exact(value: Mapping[str, object], fields: set[str], label: str) -> None:
    if not isinstance(value, Mapping) or set(value) != fields:
        raise PilotApptainerInvocationProjectionError(f"{label} fields are invalid")


@dataclass(frozen=True)
class PilotApptainerInvocationProjection:
    run_id: str
    cluster_name: str
    job_id: int
    step_id: str
    node_name: str
    invocation_ordinal: int
    invocation_identity: str
    sif_sha256: str
    command_argv_sha256: str
    witness_process_identity: str
    worker_process_vertex_id: str
    worker_task_vertex_id: str
    worker_exec_sequence: int
    worker_executable_path: str
    process_identity_status: ProjectionIdentityStatus
    endpoint_binding_status: ProjectionEndpointBindingStatus
    binding_status: str
    source_invocation_manifest_sha256: str
    source_process_projection_sha256: str
    schema_version: str = PILOT_APPTAINER_INVOCATION_PROJECTION_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != PILOT_APPTAINER_INVOCATION_PROJECTION_SCHEMA_V01:
            raise PilotApptainerInvocationProjectionError("unsupported schema")
        for field in (
            "run_id",
            "cluster_name",
            "step_id",
            "node_name",
            "witness_process_identity",
            "worker_process_vertex_id",
            "worker_task_vertex_id",
            "worker_executable_path",
            "binding_status",
        ):
            _text(getattr(self, field), field)
        _positive(self.job_id, "job_id")
        _positive(self.invocation_ordinal, "invocation_ordinal")
        _positive(self.worker_exec_sequence, "worker_exec_sequence")
        if not self.step_id.startswith(f"{self.job_id}."):
            raise PilotApptainerInvocationProjectionError(
                "step_id does not belong to job_id"
            )
        if not _INVOCATION_ID.fullmatch(self.invocation_identity):
            raise PilotApptainerInvocationProjectionError(
                "invocation_identity is invalid"
            )
        for field in (
            "sif_sha256",
            "command_argv_sha256",
            "source_invocation_manifest_sha256",
            "source_process_projection_sha256",
        ):
            _digest(getattr(self, field), field)
        witness = _PROCESS_ID.fullmatch(self.witness_process_identity)
        if witness is None:
            raise PilotApptainerInvocationProjectionError(
                "witness process identity must be start-time bound"
            )
        if self.process_identity_status is ProjectionIdentityStatus.VERIFIED_START:
            if (
                self.witness_process_identity != self.worker_process_vertex_id
                or self.binding_status != "witness-worker-exec-confirmed"
            ):
                raise PilotApptainerInvocationProjectionError(
                    "verified witness/worker binding is inconsistent"
                )
        elif self.process_identity_status is ProjectionIdentityStatus.OBSERVED_BIRTH:
            worker = _FORK_PROCESS_ID.fullmatch(self.worker_process_vertex_id)
            if (
                worker is None
                or worker.group("boot") != witness.group("boot")
                or worker.group("pid") != witness.group("pid")
                or self.binding_status
                != "snapshot-to-fork-worker-exec-corroborated"
            ):
                raise PilotApptainerInvocationProjectionError(
                    "snapshot-to-fork witness/worker binding is inconsistent"
                )
        else:
            raise PilotApptainerInvocationProjectionError(
                "worker process identity is not strong"
            )
        if (
            self.endpoint_binding_status
            is not ProjectionEndpointBindingStatus.CONFIRMED
        ):
            raise PilotApptainerInvocationProjectionError(
                "worker exec endpoint must be confirmed"
            )


def _manifest_file(
    manifest: Mapping[str, object], name: str, digest: str, size: int
) -> None:
    files = manifest.get("files")
    if not isinstance(files, list):
        raise PilotApptainerInvocationProjectionError("manifest files are invalid")
    matches = [
        item for item in files
        if isinstance(item, dict) and item.get("path") == name
    ]
    if len(matches) != 1:
        raise PilotApptainerInvocationProjectionError(
            f"manifest must bind exactly one {name}"
        )
    if matches[0].get("sha256") != digest or matches[0].get("size_bytes") != size:
        raise PilotApptainerInvocationProjectionError(
            f"manifest {name} digest or size disagrees"
        )


def project_pilot_apptainer_invocation(
    *,
    manifest: Mapping[str, object],
    manifest_sha256: str,
    plan: Mapping[str, object],
    plan_sha256: str,
    candidate: Mapping[str, object],
    candidate_sha256: str,
    qualification: Mapping[str, object],
    qualification_sha256: str,
    process_projection: PilotTaskProcessProjection,
    process_projection_sha256: str,
) -> PilotApptainerInvocationProjection:
    """Join a qualified invocation to one strong process and one worker exec."""

    if not isinstance(process_projection, PilotTaskProcessProjection):
        raise TypeError("process_projection must be PilotTaskProcessProjection")
    for value, field in (
        (manifest_sha256, "manifest_sha256"),
        (plan_sha256, "plan_sha256"),
        (candidate_sha256, "candidate_sha256"),
        (qualification_sha256, "qualification_sha256"),
        (process_projection_sha256, "process_projection_sha256"),
    ):
        _digest(value, field)
    if hashlib.sha256(_canonical(manifest)).hexdigest() != manifest_sha256:
        raise PilotApptainerInvocationProjectionError("manifest digest disagrees")
    if hashlib.sha256(_canonical(plan)).hexdigest() != plan_sha256:
        raise PilotApptainerInvocationProjectionError("plan digest disagrees")
    if hashlib.sha256(_canonical(candidate)).hexdigest() != candidate_sha256:
        raise PilotApptainerInvocationProjectionError("candidate digest disagrees")
    if (
        hashlib.sha256(_canonical(qualification)).hexdigest()
        != qualification_sha256
    ):
        raise PilotApptainerInvocationProjectionError(
            "qualification digest disagrees"
        )
    if hashlib.sha256(
        encode_pilot_task_process_projection(process_projection)
    ).hexdigest() != process_projection_sha256:
        raise PilotApptainerInvocationProjectionError("projection digest disagrees")

    _exact(
        manifest,
        {
            "evidence_schema_version",
            "files",
            "invocation_identity",
            "invocation_ordinal",
            "invocation_plan_sha256",
            "qualification_disposition",
            "run_id",
            "schema_version",
        },
        "manifest",
    )
    if manifest["schema_version"] != "ambit.pilot-harness-invocation-manifest/v0.1":
        raise PilotApptainerInvocationProjectionError("manifest schema is invalid")
    if manifest["evidence_schema_version"] != (
        "ambit.pilot-harness-invocation-evidence/v0.1"
    ):
        raise PilotApptainerInvocationProjectionError("evidence schema is invalid")
    _exact(
        plan,
        {
            "command_argv_sha256",
            "invocation_ordinal",
            "nonce",
            "run_id",
            "schema_version",
            "sif_sha256",
            "witness_sha256",
            "worker_argv",
        },
        "plan",
    )
    _exact(
        candidate,
        {
            "cluster_name",
            "command_argv_sha256",
            "expected_witness_sha256",
            "gate_process_identity",
            "invocation_ordinal",
            "job_id",
            "job_root_cgroup_path",
            "node_name",
            "run_id",
            "sif_sha256",
            "step_id",
            "step_root_cgroup_path",
            "witness_process_identity",
        },
        "candidate",
    )
    _exact(
        qualification,
        {
            "disposition",
            "failures",
            "invocation_identity",
            "worker_binding_status",
        },
        "qualification",
    )
    _manifest_file(manifest, "invocation-plan.json", plan_sha256, len(_canonical(plan)))
    _manifest_file(
        manifest, "candidate.json", candidate_sha256, len(_canonical(candidate))
    )
    _manifest_file(
        manifest,
        "qualification.json",
        qualification_sha256,
        len(_canonical(qualification)),
    )
    if manifest["invocation_plan_sha256"] != plan_sha256:
        raise PilotApptainerInvocationProjectionError("manifest plan digest disagrees")

    if qualification["disposition"] != "qualified":
        raise PilotApptainerInvocationProjectionError("invocation is not qualified")
    if qualification["failures"] != []:
        raise PilotApptainerInvocationProjectionError(
            "qualified invocation contains failures"
        )
    if qualification["worker_binding_status"] != "witness-awaiting-worker-exec":
        raise PilotApptainerInvocationProjectionError(
            "qualification is not awaiting-worker-exec"
        )
    invocation_identity = _text(
        qualification["invocation_identity"], "qualification invocation identity"
    )
    if not _INVOCATION_ID.fullmatch(invocation_identity):
        raise PilotApptainerInvocationProjectionError("invocation identity is invalid")
    if (
        manifest["invocation_identity"] != invocation_identity
        or manifest["qualification_disposition"] != "qualified"
    ):
        raise PilotApptainerInvocationProjectionError(
            "manifest and qualification identity disagree"
        )

    worker_argv = plan["worker_argv"]
    if (
        not isinstance(worker_argv, list)
        or not worker_argv
        or any(not isinstance(item, str) or not item for item in worker_argv)
        or not worker_argv[0].startswith("/")
    ):
        raise PilotApptainerInvocationProjectionError("worker argv is invalid")
    command_digest = hash_command_argv(tuple(worker_argv))
    if plan["command_argv_sha256"] != command_digest:
        raise PilotApptainerInvocationProjectionError("plan command digest disagrees")
    consistency = (
        ("run_id", manifest["run_id"], plan["run_id"], candidate["run_id"]),
        (
            "invocation ordinal",
            manifest["invocation_ordinal"],
            plan["invocation_ordinal"],
            candidate["invocation_ordinal"],
        ),
        ("SIF digest", plan["sif_sha256"], candidate["sif_sha256"]),
        (
            "witness digest",
            plan["witness_sha256"],
            candidate["expected_witness_sha256"],
        ),
        (
            "command digest",
            command_digest,
            candidate["command_argv_sha256"],
        ),
    )
    for label, *values in consistency:
        if len(set(values)) != 1:
            raise PilotApptainerInvocationProjectionError(f"{label} disagrees")

    run_id = _text(candidate["run_id"], "run_id")
    if process_projection.run_id != run_id:
        raise PilotApptainerInvocationProjectionError("projection run disagrees")
    witness_identity = _text(
        candidate["witness_process_identity"], "witness process identity"
    )
    match = _PROCESS_ID.fullmatch(witness_identity)
    if match is None or match.group("boot") != process_projection.boot_id:
        raise PilotApptainerInvocationProjectionError(
            "witness process identity is invalid or from another boot"
        )
    witness_pid = int(match.group("pid"))
    witness_processes = [
        item
        for item in process_projection.process_vertices
        if item.tgid == witness_pid
    ]
    if len(witness_processes) != 1:
        raise PilotApptainerInvocationProjectionError(
            "exactly one strong witness process is required"
        )
    witness_process = witness_processes[0]
    if (
        witness_process.identity_status
        not in (
            ProjectionIdentityStatus.VERIFIED_START,
            ProjectionIdentityStatus.OBSERVED_BIRTH,
        )
        or witness_process.process_vertex_id
        not in process_projection.strong_process_candidates
    ):
        raise PilotApptainerInvocationProjectionError(
            "witness process lacks verified-start or observed-birth identity"
        )
    if witness_process.identity_status is ProjectionIdentityStatus.VERIFIED_START:
        if witness_process.process_vertex_id != witness_identity:
            raise PilotApptainerInvocationProjectionError(
                "verified-start witness identity disagrees with the snapshot"
            )
        binding_status = "witness-worker-exec-confirmed"
    else:
        fork_identity = _FORK_PROCESS_ID.fullmatch(
            witness_process.process_vertex_id
        )
        if (
            fork_identity is None
            or fork_identity.group("boot") != match.group("boot")
            or int(fork_identity.group("pid")) != witness_pid
        ):
            raise PilotApptainerInvocationProjectionError(
                "observed-birth witness identity disagrees with the snapshot"
            )
        binding_status = "snapshot-to-fork-worker-exec-corroborated"
    worker_path = worker_argv[0]
    executions = [
        item
        for item in process_projection.exec_observations
        if item.process_vertex_id == witness_process.process_vertex_id
        and item.executable_path == worker_path
    ]
    if len(executions) != 1:
        raise PilotApptainerInvocationProjectionError(
            "exactly one witness-to-worker exec is required"
        )
    execution = executions[0]
    if execution.resulting_pid != witness_pid:
        raise PilotApptainerInvocationProjectionError(
            "worker exec PID disagrees with the witness snapshot"
        )
    if execution.filename_truncated:
        raise PilotApptainerInvocationProjectionError(
            "worker executable path was truncated"
        )
    if execution.observed_filename != worker_path.encode():
        raise PilotApptainerInvocationProjectionError(
            "worker executable bytes disagree with the plan"
        )
    if (
        execution.endpoint_binding_status
        is not ProjectionEndpointBindingStatus.CONFIRMED
    ):
        raise PilotApptainerInvocationProjectionError(
            "worker exec endpoint is not confirmed"
        )

    return PilotApptainerInvocationProjection(
        run_id=run_id,
        cluster_name=_text(candidate["cluster_name"], "cluster_name"),
        job_id=_positive(candidate["job_id"], "job_id"),
        step_id=_text(candidate["step_id"], "step_id"),
        node_name=_text(candidate["node_name"], "node_name"),
        invocation_ordinal=_positive(
            candidate["invocation_ordinal"], "invocation_ordinal"
        ),
        invocation_identity=invocation_identity,
        sif_sha256=_digest(candidate["sif_sha256"], "sif_sha256"),
        command_argv_sha256=_digest(command_digest, "command_argv_sha256"),
        witness_process_identity=witness_identity,
        worker_process_vertex_id=execution.process_vertex_id,
        worker_task_vertex_id=execution.task_vertex_id,
        worker_exec_sequence=execution.source_sequence,
        worker_executable_path=worker_path,
        process_identity_status=witness_process.identity_status,
        endpoint_binding_status=execution.endpoint_binding_status,
        binding_status=binding_status,
        source_invocation_manifest_sha256=manifest_sha256,
        source_process_projection_sha256=process_projection_sha256,
    )
