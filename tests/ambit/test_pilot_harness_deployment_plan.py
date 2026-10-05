from __future__ import annotations

import dataclasses
import json
from pathlib import Path

import pytest

from src.ambit.pilot_harness_deployment_plan import (
    PilotHarnessArtifactBinding,
    PilotHarnessArtifactRole,
    PilotHarnessDeploymentPlan,
    PilotHarnessDeploymentPlanValidationError,
    pilot_harness_deployment_plan_sha256,
)
from src.ambit.storage.json_pilot_harness_deployment_plan import (
    PilotHarnessDeploymentPlanDecodeError,
    decode_pilot_harness_deployment_plan,
    encode_pilot_harness_deployment_plan,
)


DIGESTS = {
    "batch": "1" * 64,
    "harness": "2" * 64,
    "python": "3" * 64,
    "collector": "4" * 64,
    "bpf": "5" * 64,
    "scontrol": "6" * 64,
    "sacct": "7" * 64,
    "bpftool": "8" * 64,
}


def bindings() -> tuple[PilotHarnessArtifactBinding, ...]:
    return (
        PilotHarnessArtifactBinding(
            role=PilotHarnessArtifactRole.HARNESS,
            path=Path(
                "/var/lib/ambit/pilot/staging/ambit-pilot-001/"
                "ambit-pilot-harness-v01.pyz"
            ),
            sha256=DIGESTS["harness"],
            mode=0o555,
        ),
        PilotHarnessArtifactBinding(
            role=PilotHarnessArtifactRole.PYTHON_INTERPRETER,
            path=Path("/usr/bin/python3.10"),
            sha256=DIGESTS["python"],
            mode=0o755,
        ),
        PilotHarnessArtifactBinding(
            role=PilotHarnessArtifactRole.COLLECTOR,
            path=Path("/opt/ambit/ambit-process-collector-v01"),
            sha256=DIGESTS["collector"],
            mode=0o555,
        ),
        PilotHarnessArtifactBinding(
            role=PilotHarnessArtifactRole.BPF_OBJECT,
            path=Path("/opt/ambit/process_lifecycle_v01.bpf.o"),
            sha256=DIGESTS["bpf"],
            mode=0o444,
        ),
        PilotHarnessArtifactBinding(
            role=PilotHarnessArtifactRole.SCONTROL,
            path=Path("/usr/bin/scontrol"),
            sha256=DIGESTS["scontrol"],
            mode=0o755,
        ),
        PilotHarnessArtifactBinding(
            role=PilotHarnessArtifactRole.SACCT,
            path=Path("/usr/bin/sacct"),
            sha256=DIGESTS["sacct"],
            mode=0o755,
        ),
        PilotHarnessArtifactBinding(
            role=PilotHarnessArtifactRole.BPFTOOL,
            path=Path("/usr/lib/linux-tools-5.15.0-194/bpftool"),
            sha256=DIGESTS["bpftool"],
            mode=0o755,
        ),
    )


def plan() -> PilotHarnessDeploymentPlan:
    return PilotHarnessDeploymentPlan(
        run_id="ambit-pilot-001",
        nonce="a" * 64,
        cluster_name="white-lion",
        expected_submitter_uid=39200065,
        batch_plan_path=Path(
            "/nfshome/user_srishti/ambit-private-evidence/pilot-001/"
            "input/pilot-batch-plan.json"
        ),
        batch_plan_sha256=DIGESTS["batch"],
        coordination_root=Path(
            "/nfshome/user_srishti/ambit-private-evidence/pilot-001/coordination"
        ),
        evidence_root=Path("/var/lib/ambit/pilot/ambit-pilot-001"),
        eligible_nodes=("white-lion-node1", "white-lion-node2", "white-lion-node3"),
        artifacts=bindings(),
        poll_interval_milliseconds=250,
        job_ready_timeout_seconds=300,
        workflow_timeout_seconds=900,
    )


def test_plan_freezes_complete_privileged_input_boundary() -> None:
    value = plan()

    assert tuple(role.value for role in PilotHarnessArtifactRole) == (
        "harness",
        "python-interpreter",
        "collector",
        "bpf-object",
        "scontrol",
        "sacct",
        "bpftool",
    )
    assert value.eligible_nodes == (
        "white-lion-node1",
        "white-lion-node2",
        "white-lion-node3",
    )
    assert tuple(binding.role for binding in value.artifacts) == tuple(
        PilotHarnessArtifactRole
    )
    assert value.coordination_root != value.evidence_root
    assert pilot_harness_deployment_plan_sha256(value) == (
        "013da40a62aa0634ea145705d2bb4af22d95a24394815083bda4ebfa9f30cc54"
    )


@pytest.mark.parametrize(
    ("field", "changed"),
    (
        ("run_id", "bad run"),
        ("nonce", "A" * 64),
        ("cluster_name", "white lion"),
        ("expected_submitter_uid", 0),
        ("expected_submitter_uid", True),
        ("batch_plan_path", Path("relative/plan.json")),
        ("batch_plan_sha256", "0" * 63),
        ("coordination_root", Path("/")),
        ("evidence_root", Path("/var/lib/../tmp")),
        ("eligible_nodes", ("white-lion-node2", "white-lion-node1")),
        ("poll_interval_milliseconds", 0),
        ("job_ready_timeout_seconds", True),
        ("workflow_timeout_seconds", 0),
    ),
)
def test_plan_rejects_ambiguous_or_unsafe_configuration(
    field: str, changed: object
) -> None:
    with pytest.raises(PilotHarnessDeploymentPlanValidationError):
        dataclasses.replace(plan(), **{field: changed})


def test_plan_requires_each_frozen_artifact_role_exactly_once() -> None:
    original = plan()
    with pytest.raises(PilotHarnessDeploymentPlanValidationError):
        dataclasses.replace(original, artifacts=("not-a-binding",))
    with pytest.raises(PilotHarnessDeploymentPlanValidationError):
        dataclasses.replace(original, artifacts=original.artifacts[:-1])
    with pytest.raises(PilotHarnessDeploymentPlanValidationError):
        dataclasses.replace(
            original,
            artifacts=(*original.artifacts, original.artifacts[-1]),
        )
    with pytest.raises(PilotHarnessDeploymentPlanValidationError):
        dataclasses.replace(original, artifacts=tuple(reversed(original.artifacts)))


def test_artifact_bindings_reject_unsafe_paths_and_invalid_hashes() -> None:
    with pytest.raises(PilotHarnessDeploymentPlanValidationError):
        PilotHarnessArtifactBinding(
            role=PilotHarnessArtifactRole.COLLECTOR,
            path=Path("/opt/ambit/collector with spaces"),
            sha256=DIGESTS["collector"],
            mode=0o555,
        )
    with pytest.raises(PilotHarnessDeploymentPlanValidationError):
        PilotHarnessArtifactBinding(
            role=PilotHarnessArtifactRole.COLLECTOR,
            path=Path("/opt/ambit/collector"),
            sha256="not-a-digest",
            mode=0o555,
        )
    with pytest.raises(PilotHarnessDeploymentPlanValidationError):
        dataclasses.replace(bindings()[0], mode=0o777)


def test_canonical_codec_round_trips_exact_bytes() -> None:
    expected = plan()
    payload = encode_pilot_harness_deployment_plan(expected)

    assert payload.endswith(b"\n")
    assert decode_pilot_harness_deployment_plan(payload) == expected
    document = json.loads(payload)
    assert document["batch_plan_sha256"] == DIGESTS["batch"]
    assert document["expected_submitter_uid"] == 39200065
    assert document["artifacts"][0]["role"] == "harness"
    assert document["artifacts"][0]["mode"] == 0o555
    assert document["schema_version"] == "ambit.pilot-harness-deployment-plan/v0.1"


def test_codec_rejects_unknown_missing_and_noncanonical_content() -> None:
    payload = encode_pilot_harness_deployment_plan(plan())
    document = json.loads(payload)

    changed = dict(document)
    changed["unknown"] = "field"
    missing = dict(document)
    del missing["nonce"]
    reordered = json.dumps(document, indent=2).encode("utf-8") + b"\n"

    for invalid in (
        json.dumps(changed).encode("utf-8"),
        json.dumps(missing).encode("utf-8"),
        reordered,
        payload[:-1],
    ):
        with pytest.raises(PilotHarnessDeploymentPlanDecodeError):
            decode_pilot_harness_deployment_plan(invalid)


def test_deployment_plan_contract_is_public() -> None:
    import src.ambit as ambit
    from src.ambit import storage

    assert ambit.PilotHarnessDeploymentPlan is PilotHarnessDeploymentPlan
    assert (
        ambit.pilot_harness_deployment_plan_sha256
        is pilot_harness_deployment_plan_sha256
    )
    assert (
        storage.encode_pilot_harness_deployment_plan
        is encode_pilot_harness_deployment_plan
    )
    assert (
        storage.decode_pilot_harness_deployment_plan
        is decode_pilot_harness_deployment_plan
    )
