from __future__ import annotations

import uuid

import pytest

from src.ambit.identifiers import (
    IdentityValidationError,
    RawEvidenceReference,
    canonical_record_id,
    classification_id,
    graph_edge_id,
    graph_vertex_id,
    new_run_id,
)


def raw(artifact: str = "filesystem", locator: str = "line:42") -> RawEvidenceReference:
    return RawEvidenceReference(artifact_id=artifact, record_locator=locator)


def test_new_run_id_is_canonical_uuid4() -> None:
    value = new_run_id()
    parsed = uuid.UUID(value)

    assert parsed.version == 4
    assert str(parsed) == value


def test_new_run_ids_are_not_reused() -> None:
    assert new_run_id() != new_run_id()


@pytest.mark.parametrize(
    ("artifact_id", "record_locator"),
    [("", "line:1"), ("filesystem", ""), (" ", "line:1"), ("filesystem", " ")],
)
def test_raw_evidence_reference_rejects_blank_parts(
    artifact_id: str, record_locator: str
) -> None:
    with pytest.raises(IdentityValidationError):
        RawEvidenceReference(artifact_id=artifact_id, record_locator=record_locator)


def test_canonical_record_id_is_independent_of_mapping_and_evidence_order() -> None:
    first = canonical_record_id(
        schema_version="ambit.operation/v0.1",
        producer_version="normalizer/v0.1",
        content={"operation": "read", "resource": {"path": "input/a.csv"}},
        evidence=(raw("b", "line:2"), raw("a", "line:1")),
    )
    second = canonical_record_id(
        schema_version="ambit.operation/v0.1",
        producer_version="normalizer/v0.1",
        content={"resource": {"path": "input/a.csv"}, "operation": "read"},
        evidence=(raw("a", "line:1"), raw("b", "line:2")),
    )

    assert first == second
    assert first.startswith("record-sha256:")
    assert len(first.removeprefix("record-sha256:")) == 64


@pytest.mark.parametrize(
    "changed",
    [
        {"schema_version": "ambit.operation/v0.2"},
        {"producer_version": "normalizer/v0.2"},
        {"content": {"operation": "write", "resource": {"path": "input/a.csv"}}},
        {"evidence": (raw("a", "line:99"),)},
    ],
)
def test_canonical_record_id_changes_when_identity_input_changes(changed: dict) -> None:
    arguments = {
        "schema_version": "ambit.operation/v0.1",
        "producer_version": "normalizer/v0.1",
        "content": {"operation": "read", "resource": {"path": "input/a.csv"}},
        "evidence": (raw("a", "line:1"),),
    }
    original = canonical_record_id(**arguments)
    arguments.update(changed)

    assert canonical_record_id(**arguments) != original


def test_repeated_identical_operations_remain_distinct_by_raw_reference() -> None:
    shared = {
        "schema_version": "ambit.operation/v0.1",
        "producer_version": "normalizer/v0.1",
        "content": {"operation": "read", "resource": "input/a.csv"},
    }

    first = canonical_record_id(**shared, evidence=(raw(locator="line:10"),))
    second = canonical_record_id(**shared, evidence=(raw(locator="line:11"),))

    assert first != second


def test_duplicate_raw_references_are_rejected() -> None:
    duplicate = raw()
    with pytest.raises(IdentityValidationError, match="duplicate"):
        canonical_record_id(
            schema_version="ambit.operation/v0.1",
            producer_version="normalizer/v0.1",
            content={"operation": "read"},
            evidence=(duplicate, duplicate),
        )


def test_classification_id_changes_with_interpretation_versions_and_result() -> None:
    base = {
        "operation_record_id": "record-sha256:" + "a" * 64,
        "contract_version": "contract/v0.1",
        "state_reconstructor_version": "state/v0.1",
        "classifier_version": "classifier/v0.1",
        "decision": "permitted",
        "matched_rule": "read-input",
    }
    original = classification_id(**base)

    for key, value in (
        ("contract_version", "contract/v0.2"),
        ("state_reconstructor_version", "state/v0.2"),
        ("classifier_version", "classifier/v0.2"),
        ("decision", "outside-contract"),
        ("matched_rule", None),
    ):
        changed = dict(base)
        changed[key] = value
        assert classification_id(**changed) != original


def test_graph_vertex_id_is_reproducible_and_run_scoped() -> None:
    shared = {
        "vertex_type": "slurm-job",
        "canonical_identity": "cluster-a/job-4182",
        "graph_builder_version": "graph@0.1",
        "certainty": "confirmed",
        "derivation_rule": "confirmed-worker-job",
        "support_references": ("record:record-sha256:" + "c" * 64,),
    }
    first = graph_vertex_id(
        run_id="run-a",
        **shared,
    )
    repeated = graph_vertex_id(
        run_id="run-a",
        **shared,
    )
    other_run = graph_vertex_id(
        run_id="run-b",
        **shared,
    )

    assert first == repeated
    assert first != other_run


def test_graph_edge_id_ignores_supporting_record_order() -> None:
    arguments = {
        "run_id": "run-a",
        "source_vertex_id": "vertex-sha256:" + "a" * 64,
        "relationship": "submitted",
        "target_vertex_id": "vertex-sha256:" + "b" * 64,
        "graph_builder_version": "graph@0.1",
        "certainty": "confirmed",
        "derivation_rule": "submission-binding",
    }

    first = graph_edge_id(
        **arguments,
        support_references=(
            "record:record-sha256:" + "d" * 64,
            "record:record-sha256:" + "c" * 64,
        ),
    )
    second = graph_edge_id(
        **arguments,
        support_references=(
            "record:record-sha256:" + "c" * 64,
            "record:record-sha256:" + "d" * 64,
        ),
    )

    assert first == second
    assert first.startswith("edge-sha256:")


@pytest.mark.parametrize("field", ["certainty", "derivation_rule", "support_references"])
def test_graph_vertex_id_changes_with_meaning_bearing_input(field: str) -> None:
    arguments = {
        "run_id": "run-a",
        "vertex_type": "slurm-job",
        "canonical_identity": "cluster-a/job-4182",
        "graph_builder_version": "graph@0.1",
        "certainty": "confirmed",
        "derivation_rule": "confirmed-worker-job",
        "support_references": ("record:record-sha256:" + "c" * 64,),
    }
    changed = dict(arguments)
    changed[field] = {
        "certainty": "uncertain",
        "derivation_rule": "candidate-worker-job",
        "support_references": ("record:record-sha256:" + "d" * 64,),
    }[field]

    assert graph_vertex_id(**arguments) != graph_vertex_id(**changed)


@pytest.mark.parametrize(
    "content",
    [
        {"bad": float("nan")},
        {"bad": {1, 2}},
        {"bad": object()},
    ],
)
def test_record_identity_rejects_non_canonical_json_values(content: dict) -> None:
    with pytest.raises(IdentityValidationError):
        canonical_record_id(
            schema_version="ambit.operation/v0.1",
            producer_version="normalizer/v0.1",
            content=content,
            evidence=(raw(),),
        )
