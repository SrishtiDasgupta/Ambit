from __future__ import annotations

import hashlib

import pytest

from src.ambit.pilot_apptainer_invocation import hash_command_argv
from src.ambit.pilot_apptainer_invocation_plan import (
    PilotApptainerInvocationPlan,
    PilotApptainerInvocationPlanError,
    encode_pilot_apptainer_invocation_plan,
    pilot_apptainer_invocation_plan_sha256,
)


def plan() -> PilotApptainerInvocationPlan:
    return PilotApptainerInvocationPlan(
        "ambit-invocation-plan-001",
        "a" * 64,
        1,
        "b" * 64,
        "c" * 64,
        (
            "/opt/ambit/bin/pilot-csv-summary",
            "/ambit/input/input.csv",
            "/ambit/output/result.json",
        ),
    )


def test_plan_freezes_exact_sif_witness_ordinal_and_worker_argv() -> None:
    value = plan()
    payload = encode_pilot_apptainer_invocation_plan(value)

    assert value.command_argv_sha256 == hash_command_argv(value.worker_argv)
    assert b'"invocation_ordinal":1' in payload
    assert b'"witness_sha256":"' + b"c" * 64 + b'"' in payload
    assert b'"worker_argv":["/opt/ambit/bin/pilot-csv-summary"' in payload
    assert pilot_apptainer_invocation_plan_sha256(value) == hashlib.sha256(
        payload
    ).hexdigest()


@pytest.mark.parametrize(
    ("ordinal", "witness_sha256", "worker_argv"),
    [
        (0, "c" * 64, ("/opt/ambit/bin/worker",)),
        (1, "C" * 64, ("/opt/ambit/bin/worker",)),
        (1, "c" * 64, ("relative-worker",)),
        (1, "c" * 64, ()),
    ],
)
def test_plan_rejects_ambiguous_or_incomplete_invocations(
    ordinal: int,
    witness_sha256: str,
    worker_argv: tuple[str, ...],
) -> None:
    with pytest.raises(PilotApptainerInvocationPlanError):
        PilotApptainerInvocationPlan(
            "ambit-invocation-plan-001",
            "a" * 64,
            ordinal,
            "b" * 64,
            witness_sha256,
            worker_argv,
        )
