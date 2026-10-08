from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.pilot_apptainer_invocation_plan import (
    PilotApptainerInvocationPlan,
    encode_pilot_apptainer_invocation_plan,
)
from src.ambit.pilot_apptainer_invocation_projection import (
    PilotApptainerInvocationProjectionError,
    project_pilot_apptainer_invocation,
)
from src.ambit.pilot_process_scope_normalizer import normalize_pilot_process_scope
from src.ambit.pilot_task_ancestry_normalizer import (
    VerifiedProcessAnchor,
    normalize_pilot_task_ancestry,
)
from src.ambit.pilot_task_process_projection import (
    ProjectionEndpointBindingStatus,
    ProjectionIdentityStatus,
    project_pilot_tasks_and_processes,
)
from src.ambit.storage.json_pilot_apptainer_invocation_projection import (
    decode_pilot_apptainer_invocation_projection,
    encode_pilot_apptainer_invocation_projection,
    read_pilot_apptainer_invocation_projection,
    write_pilot_apptainer_invocation_projection,
)
from src.ambit.storage.json_pilot_task_process_projection import (
    encode_pilot_task_process_projection,
)
from tests.ambit.test_pilot_process_scope_normalizer import (
    BOOT_ID,
    JOB_BATCH_ID,
    JOB_ID,
    RUN_ID,
    WORKLOAD_STEP_ID,
    clean_stream,
    evidence,
)
from tests.ambit.test_pilot_task_ancestry_normalizer import execute, fork, observed


WORKER = "/opt/ambit/bin/pilot-csv-summary"
INVOCATION_ID = "apptainer-invocation-sha256:" + "d" * 64
WITNESS_PID = 120
WITNESS_START = 12_000


def canonical(value: object) -> bytes:
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()


def inputs(*, observed_birth: bool = False):
    records = clean_stream(*(
        (
            observed(1, 110, 110),
            fork(2, 110, WITNESS_PID, 110),
            execute(3, WITNESS_PID, WITNESS_PID, WITNESS_PID, WORKER.encode()),
            observed(4, WITNESS_PID, WITNESS_PID),
        )
        if observed_birth
        else (
            observed(1, WITNESS_PID, WITNESS_PID),
            execute(2, WITNESS_PID, WITNESS_PID, WITNESS_PID, WORKER.encode()),
            observed(3, WITNESS_PID, WITNESS_PID),
        )
    ))
    scope = normalize_pilot_process_scope(evidence(), records)
    ancestry = normalize_pilot_task_ancestry(
        boot_id=BOOT_ID,
        records=records,
        scope_normalization=scope,
        verified_anchors=(
            VerifiedProcessAnchor(
                110 if observed_birth else WITNESS_PID,
                11_000 if observed_birth else WITNESS_START,
                JOB_BATCH_ID if observed_birth else WORKLOAD_STEP_ID,
                "verified-parent" if observed_birth else "verified-in-container-witness",
            ),
        ),
    )
    projection = project_pilot_tasks_and_processes(
        ancestry=ancestry,
        source_task_ancestry_sha256="9" * 64,
    )
    projection_payload = encode_pilot_task_process_projection(projection)
    projection_sha256 = hashlib.sha256(projection_payload).hexdigest()
    plan = PilotApptainerInvocationPlan(
        RUN_ID,
        "a" * 64,
        1,
        "b" * 64,
        "c" * 64,
        (WORKER, "/ambit/input/input.csv", "/ambit/output/result.json"),
    )
    plan_payload = encode_pilot_apptainer_invocation_plan(plan)
    candidate = {
        "cluster_name": "white-lion",
        "command_argv_sha256": plan.command_argv_sha256,
        "expected_witness_sha256": plan.witness_sha256,
        "gate_process_identity": f"linux-process:{BOOT_ID}:110:start:11000",
        "invocation_ordinal": 1,
        "job_id": JOB_ID,
        "job_root_cgroup_path": f"/system.slice/slurmstepd.scope/job_{JOB_ID}",
        "node_name": "white-lion-node1",
        "run_id": RUN_ID,
        "sif_sha256": plan.sif_sha256,
        "step_id": f"{JOB_ID}.0",
        "step_root_cgroup_path": (
            f"/system.slice/slurmstepd.scope/job_{JOB_ID}/step_0/user/task_0"
        ),
        "witness_process_identity": (
            f"linux-process:{BOOT_ID}:{WITNESS_PID}:start:{WITNESS_START}"
        ),
    }
    qualification = {
        "disposition": "qualified",
        "failures": [],
        "invocation_identity": INVOCATION_ID,
        "worker_binding_status": "witness-awaiting-worker-exec",
    }
    payloads = {
        "invocation-plan.json": plan_payload,
        "candidate.json": canonical(candidate),
        "qualification.json": canonical(qualification),
    }
    manifest = {
        "evidence_schema_version": "ambit.pilot-harness-invocation-evidence/v0.1",
        "files": [
            {
                "path": name,
                "sha256": hashlib.sha256(payload).hexdigest(),
                "size_bytes": len(payload),
            }
            for name, payload in sorted(payloads.items())
        ],
        "invocation_identity": INVOCATION_ID,
        "invocation_ordinal": 1,
        "invocation_plan_sha256": hashlib.sha256(plan_payload).hexdigest(),
        "qualification_disposition": "qualified",
        "run_id": RUN_ID,
        "schema_version": "ambit.pilot-harness-invocation-manifest/v0.1",
    }
    manifest_payload = canonical(manifest)
    return {
        "manifest": manifest,
        "manifest_sha256": hashlib.sha256(manifest_payload).hexdigest(),
        "plan": json.loads(plan_payload),
        "plan_sha256": hashlib.sha256(plan_payload).hexdigest(),
        "candidate": candidate,
        "candidate_sha256": hashlib.sha256(payloads["candidate.json"]).hexdigest(),
        "qualification": qualification,
        "qualification_sha256": hashlib.sha256(
            payloads["qualification.json"]
        ).hexdigest(),
        "process_projection": projection,
        "process_projection_sha256": projection_sha256,
    }


def build(**changes):
    values = inputs()
    manifest_changed = False
    if "candidate" in changes and "candidate_sha256" not in changes:
        payload = canonical(changes["candidate"])
        changes["candidate_sha256"] = hashlib.sha256(payload).hexdigest()
        entry = next(
            item for item in values["manifest"]["files"]
            if item["path"] == "candidate.json"
        )
        entry.update(sha256=changes["candidate_sha256"], size_bytes=len(payload))
        manifest_changed = True
    if "qualification" in changes and "qualification_sha256" not in changes:
        payload = canonical(changes["qualification"])
        changes["qualification_sha256"] = hashlib.sha256(payload).hexdigest()
        entry = next(
            item for item in values["manifest"]["files"]
            if item["path"] == "qualification.json"
        )
        entry.update(sha256=changes["qualification_sha256"], size_bytes=len(payload))
        values["manifest"]["qualification_disposition"] = changes[
            "qualification"
        ]["disposition"]
        manifest_changed = True
    if (
        "process_projection" in changes
        and "process_projection_sha256" not in changes
    ):
        changes["process_projection_sha256"] = hashlib.sha256(
            encode_pilot_task_process_projection(changes["process_projection"])
        ).hexdigest()
    if manifest_changed and "manifest_sha256" not in changes:
        changes["manifest_sha256"] = hashlib.sha256(
            canonical(values["manifest"])
        ).hexdigest()
    values.update(changes)
    return project_pilot_apptainer_invocation(**values)


def test_qualified_witness_exec_projects_one_source_bound_invocation() -> None:
    result = build()

    assert result.invocation_identity == INVOCATION_ID
    assert result.invocation_ordinal == 1
    assert result.witness_process_identity.endswith(
        f":{WITNESS_PID}:start:{WITNESS_START}"
    )
    assert result.worker_process_vertex_id == result.witness_process_identity
    assert result.worker_executable_path == WORKER
    assert result.worker_exec_sequence == 2
    assert result.process_identity_status is ProjectionIdentityStatus.VERIFIED_START
    assert (
        result.endpoint_binding_status
        is ProjectionEndpointBindingStatus.CONFIRMED
    )
    assert result.binding_status == "witness-worker-exec-confirmed"


def test_snapshot_witness_and_observed_birth_are_explicitly_corroborated() -> None:
    values = inputs(observed_birth=True)

    result = project_pilot_apptainer_invocation(**values)

    assert result.witness_process_identity.endswith(
        f":{WITNESS_PID}:start:{WITNESS_START}"
    )
    assert result.worker_process_vertex_id.endswith(f":{WITNESS_PID}:fork:2")
    assert result.witness_process_identity != result.worker_process_vertex_id
    assert result.worker_exec_sequence == 3
    assert result.process_identity_status is ProjectionIdentityStatus.OBSERVED_BIRTH
    assert result.binding_status == "snapshot-to-fork-worker-exec-corroborated"


def test_projection_round_trips_as_canonical_json() -> None:
    result = build()
    payload = encode_pilot_apptainer_invocation_projection(result)

    assert decode_pilot_apptainer_invocation_projection(payload) == result
    assert payload.endswith(b"\n")


def test_projection_store_is_private_immutable_and_canonical(tmp_path: Path) -> None:
    destination = tmp_path / "apptainer-invocation-projection.json"
    result = build()

    write_pilot_apptainer_invocation_projection(destination, result)

    assert read_pilot_apptainer_invocation_projection(destination) == result
    assert destination.read_bytes() == encode_pilot_apptainer_invocation_projection(
        result
    )
    assert destination.stat().st_mode & 0o777 == 0o600
    with pytest.raises(FileExistsError):
        write_pilot_apptainer_invocation_projection(destination, result)


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("disposition", "rejected", "qualified"),
        ("worker_binding_status", "unbound", "awaiting-worker-exec"),
        ("invocation_identity", "apptainer-invocation-sha256:" + "e" * 64, "identity"),
    ],
)
def test_unqualified_or_mismatched_qualification_fails_closed(
    field: str, value: object, message: str
) -> None:
    changed = dict(inputs()["qualification"])
    changed[field] = value

    with pytest.raises(PilotApptainerInvocationProjectionError, match=message):
        build(qualification=changed)


def test_missing_or_ambiguous_worker_exec_fails_closed() -> None:
    values = inputs()
    projection = values["process_projection"]

    with pytest.raises(PilotApptainerInvocationProjectionError, match="exactly one"):
        build(process_projection=replace(projection, exec_observations=()))
    with pytest.raises(PilotApptainerInvocationProjectionError, match="exactly one"):
        build(
            process_projection=replace(
                projection,
                exec_observations=(
                    projection.exec_observations[0],
                    replace(projection.exec_observations[0], source_sequence=4),
                ),
            )
        )


def test_path_match_cannot_upgrade_a_different_process() -> None:
    values = inputs()
    candidate = dict(values["candidate"])
    candidate["witness_process_identity"] = (
        f"linux-process:{BOOT_ID}:121:start:12100"
    )

    with pytest.raises(PilotApptainerInvocationProjectionError, match="witness process"):
        build(candidate=candidate)


def test_truncated_exec_or_non_candidate_witness_cannot_bind_the_worker() -> None:
    values = inputs()
    projection = values["process_projection"]
    execution = projection.exec_observations[0]

    with pytest.raises(PilotApptainerInvocationProjectionError, match="truncated"):
        build(
            process_projection=replace(
                projection,
                exec_observations=(replace(execution, filename_truncated=True),),
            )
        )
    with pytest.raises(PilotApptainerInvocationProjectionError, match="verified-start"):
        build(
            process_projection=replace(
                projection,
                strong_process_candidates=(),
            )
        )


def test_manifest_or_source_digest_disagreement_fails_closed() -> None:
    with pytest.raises(PilotApptainerInvocationProjectionError, match="candidate digest"):
        build(candidate_sha256="f" * 64)
    with pytest.raises(PilotApptainerInvocationProjectionError, match="projection digest"):
        build(process_projection_sha256="f" * 64)
