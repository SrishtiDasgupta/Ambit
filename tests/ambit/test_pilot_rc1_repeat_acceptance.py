from __future__ import annotations

from dataclasses import replace

import pytest

from src.ambit.pilot_rc1_repeat_acceptance import (
    PilotRC1RepeatAcceptanceError,
    PilotRC1RunObservation,
    assess_pilot_rc1_repeats,
)


def observation(repeat: int) -> PilotRC1RunObservation:
    return PilotRC1RunObservation(
        run_id=f"ambit-identity-pilot-20261012-rc1-{repeat:03d}",
        job_id=14145 + repeat,
        nonce=f"{repeat:064x}",
        allocated_node="white-lion-node1",
        completed_nodes=1,
        not_allocated_nodes=15,
        archive_count=16,
        preservation_sha256=f"{repeat + 10:064x}",
        completed_archive_sha256=f"{repeat + 15:064x}",
        artifact_bindings=(
            ("filesystem-collector", "c" * 64),
            ("gate", "a" * 64),
            ("harness", "b" * 64),
        ),
        task_input_sha256="d" * 64,
        task_output_sha256="e" * 64,
        invocation_disposition="qualified",
        invocation_worker_binding="witness-awaiting-worker-exec",
        process_disposition="sealed",
        process_event_count=133,
        filesystem_disposition="sealed",
        filesystem_event_count=1300 + repeat,
        filesystem_enriched_count=840 + repeat,
        accounting_state="COMPLETED",
        accounting_return_code=0,
        graph_input_sha256=f"{repeat + 20:064x}",
        derived_replay_identical=True,
        structural_signature=(
            ("vertex:compute-node", 1),
            ("vertex:process", 17),
            ("vertex:slurm-job", 1),
            ("vertex:slurm-step", 1),
            ("relationship:parent-of", 15),
            ("relationship:observed-within", 17),
        ),
        deferred_identities=(
            "agent-or-controller",
            "container-instance",
            "executable-identity",
        ),
    )


def test_three_clean_structurally_identical_repeats_qualify() -> None:
    report = assess_pilot_rc1_repeats(
        (observation(1), observation(2), observation(3))
    )

    assert report.disposition == "qualified"
    assert report.failures == ()
    assert report.repeat_count == 3
    assert report.experiment_epoch_eligible is False
    assert report.compatibility_scope == "pilot-spine"
    assert report.process_event_counts == (133, 133, 133)
    assert report.filesystem_event_counts == (1301, 1302, 1303)


def test_runtime_graph_hashes_and_filesystem_counts_may_differ() -> None:
    values = (observation(1), observation(2), observation(3))

    report = assess_pilot_rc1_repeats(values)

    assert len(set(report.graph_input_sha256s)) == 3
    assert report.structural_signature == values[0].structural_signature


@pytest.mark.parametrize(
    ("field", "value", "failure"),
    (
        ("process_disposition", "rejected", "process-channel-not-sealed"),
        ("accounting_return_code", 70, "slurm-accounting-not-successful"),
        ("derived_replay_identical", False, "derived-replay-not-reproducible"),
        ("completed_nodes", 0, "cluster-terminal-cardinality-invalid"),
    ),
)
def test_dirty_repeat_is_rejected(field: str, value: object, failure: str) -> None:
    values = [observation(1), observation(2), observation(3)]
    values[1] = replace(values[1], **{field: value})

    report = assess_pilot_rc1_repeats(tuple(values))

    assert report.disposition == "rejected"
    assert failure in report.failures


def test_structural_difference_is_rejected() -> None:
    values = [observation(1), observation(2), observation(3)]
    values[2] = replace(
        values[2],
        structural_signature=values[2].structural_signature
        + (("relationship:parent-of", 1),),
    )

    report = assess_pilot_rc1_repeats(tuple(values))

    assert "structural-classification-mismatch" in report.failures


def test_artifact_drift_is_rejected() -> None:
    values = [observation(1), observation(2), observation(3)]
    values[2] = replace(
        values[2],
        artifact_bindings=(
            ("filesystem-collector", "f" * 64),
        )
        + values[2].artifact_bindings[1:],
    )

    report = assess_pilot_rc1_repeats(tuple(values))

    assert "artifact-binding-mismatch" in report.failures


def test_exactly_three_fresh_runs_are_required() -> None:
    with pytest.raises(PilotRC1RepeatAcceptanceError, match="exactly three"):
        assess_pilot_rc1_repeats((observation(1), observation(2)))

    duplicate = replace(observation(2), run_id=observation(1).run_id)
    with pytest.raises(PilotRC1RepeatAcceptanceError, match="unique"):
        assess_pilot_rc1_repeats((observation(1), duplicate, observation(3)))
