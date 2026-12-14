from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.pilot_job_graph_input import (
    PilotGraphDeferredKind,
    PilotGraphRelationship,
    PilotGraphVertexType,
    PilotJobGraphInputError,
    build_pilot_job_graph_input,
)
from src.ambit.storage.json_pilot_job_graph_input import (
    decode_pilot_job_graph_input,
    encode_pilot_job_graph_input,
)
from src.ambit.storage.json_pilot_process_parent_reconciliation import (
    encode_pilot_process_parent_reconciliation,
)
from src.ambit.storage.json_pilot_task_process_projection import (
    encode_pilot_task_process_projection,
)
from tests.ambit.test_pilot_process_parent_reconciliation import (
    SOURCE_SHA256,
    projection,
)
from src.ambit.pilot_process_parent_reconciliation import (
    UnresolvedProcessSpawnSource,
    reconcile_pilot_process_parents,
)


def _inputs():
    projected = projection()
    projection_payload = encode_pilot_task_process_projection(projected)
    projection_sha256 = hashlib.sha256(projection_payload).hexdigest()
    reconciled = reconcile_pilot_process_parents(
        projection=projected,
        source_projection_sha256=projection_sha256,
    )
    reconciliation_payload = encode_pilot_process_parent_reconciliation(reconciled)
    reconciliation_sha256 = hashlib.sha256(reconciliation_payload).hexdigest()
    manifest = {
        "schema_version": "ambit.pilot-identity-derivation-manifest/v0.3",
        "run_id": projected.run_id,
        "cluster_name": "white-lion",
        "node_name": "white-lion-node1",
        "job_id": 14136,
        "step_id": "14136.0",
        "boot_id": projected.boot_id,
        "source_run_outcome_sha256": "1" * 64,
        "source_process_stream_sha256": "2" * 64,
        "verified_anchor_count": 4,
        "verified_parent_link_count": 2,
        "artifacts": [
            {
                "name": "task-process-projection.json",
                "sha256": projection_sha256,
                "size_bytes": len(projection_payload),
            },
            {
                "name": "process-parent-reconciliation.json",
                "sha256": reconciliation_sha256,
                "size_bytes": len(reconciliation_payload),
            },
        ],
    }
    manifest_payload = (
        json.dumps(manifest, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()
    return (
        manifest,
        hashlib.sha256(manifest_payload).hexdigest(),
        projected,
        projection_sha256,
        reconciled,
        reconciliation_sha256,
    )


def _build():
    manifest, manifest_sha, projected, projection_sha, reconciled, reconciliation_sha = _inputs()
    return build_pilot_job_graph_input(
        manifest=manifest,
        manifest_sha256=manifest_sha,
        projection=projected,
        projection_sha256=projection_sha,
        reconciliation=reconciled,
        reconciliation_sha256=reconciliation_sha,
    )


def _manifest_sha256(manifest: dict[str, object]) -> str:
    return hashlib.sha256(
        (json.dumps(manifest, sort_keys=True, separators=(",", ":")) + "\n").encode()
    ).hexdigest()


def _bind_reconciliation(
    manifest: dict[str, object], reconciliation
) -> tuple[str, str]:
    payload = encode_pilot_process_parent_reconciliation(reconciliation)
    digest = hashlib.sha256(payload).hexdigest()
    artifact = next(
        item
        for item in manifest["artifacts"]
        if item["name"] == "process-parent-reconciliation.json"
    )
    artifact["sha256"] = digest
    artifact["size_bytes"] = len(payload)
    return digest, _manifest_sha256(manifest)


def _bind_projection(manifest: dict[str, object], projected) -> tuple[str, str]:
    payload = encode_pilot_task_process_projection(projected)
    digest = hashlib.sha256(payload).hexdigest()
    artifact = next(
        item
        for item in manifest["artifacts"]
        if item["name"] == "task-process-projection.json"
    )
    artifact["sha256"] = digest
    artifact["size_bytes"] = len(payload)
    return digest, _manifest_sha256(manifest)


def test_contract_contains_only_proven_vertex_and_relationship_types() -> None:
    result = _build()

    counts = {kind: 0 for kind in PilotGraphVertexType}
    for vertex in result.vertices:
        counts[vertex.vertex_type] += 1
    assert counts == {
        PilotGraphVertexType.SLURM_JOB: 1,
        PilotGraphVertexType.SLURM_STEP: 1,
        PilotGraphVertexType.COMPUTE_NODE: 1,
        PilotGraphVertexType.PROCESS: 5,
    }
    relationship_counts = {kind: 0 for kind in PilotGraphRelationship}
    for edge in result.relationships:
        relationship_counts[edge.relationship] += 1
    assert relationship_counts == {
        PilotGraphRelationship.SCHEDULED_ON: 1,
        PilotGraphRelationship.PART_OF: 1,
        PilotGraphRelationship.PARENT_OF: 3,
        PilotGraphRelationship.OBSERVED_WITHIN: 5,
    }
    assert {item.kind for item in result.deferred} == {
        PilotGraphDeferredKind.CONTAINER_INSTANCE,
        PilotGraphDeferredKind.EXECUTABLE_IDENTITY,
        PilotGraphDeferredKind.AGENT_OR_CONTROLLER,
    }


def test_every_assertion_has_exact_artifact_and_json_pointer_support() -> None:
    result = _build()

    assertions = (*result.vertices, *result.relationships)
    assert assertions
    assert all(item.support_references for item in assertions)
    assert all(
        support.artifact_name in {
            "identity-derivation-manifest.json",
            "task-process-projection.json",
            "process-parent-reconciliation.json",
        }
        and support.json_pointer.startswith("/")
        for item in assertions
        for support in item.support_references
    )


def test_scope_mapping_does_not_invent_a_step_membership() -> None:
    result = _build()
    by_id = {item.vertex_id: item for item in result.vertices}
    scope_edges = [
        item
        for item in result.relationships
        if item.relationship is PilotGraphRelationship.OBSERVED_WITHIN
    ]
    assert len(scope_edges) == 5
    assert {
        by_id[item.target_vertex_id].vertex_type for item in scope_edges
    } == {PilotGraphVertexType.SLURM_JOB}


def test_input_order_does_not_change_canonical_output() -> None:
    result = _build()
    reordered = replace(
        result,
        vertices=tuple(reversed(result.vertices)),
        relationships=tuple(reversed(result.relationships)),
        deferred=tuple(reversed(result.deferred)),
    )
    assert encode_pilot_job_graph_input(reordered) == encode_pilot_job_graph_input(result)
    assert decode_pilot_job_graph_input(encode_pilot_job_graph_input(result)) == result


def test_manifest_artifact_digest_disagreement_fails_closed() -> None:
    manifest, manifest_sha, projected, projection_sha, reconciled, reconciliation_sha = _inputs()
    manifest["artifacts"][0]["sha256"] = "f" * 64
    manifest_sha = _manifest_sha256(manifest)

    with pytest.raises(PilotJobGraphInputError, match="projection digest"):
        build_pilot_job_graph_input(
            manifest=manifest,
            manifest_sha256=manifest_sha,
            projection=projected,
            projection_sha256=projection_sha,
            reconciliation=reconciled,
            reconciliation_sha256=reconciliation_sha,
        )


def test_unknown_or_conflicting_parent_endpoint_fails_closed() -> None:
    manifest, manifest_sha, projected, projection_sha, reconciled, reconciliation_sha = _inputs()
    bad = replace(
        reconciled,
        relationships=(
            replace(
                reconciled.relationships[0],
                parent_process_vertex_id="aaa-unknown-process",
            ),
            *reconciled.relationships[1:],
        ),
    )
    reconciliation_sha, manifest_sha = _bind_reconciliation(manifest, bad)

    with pytest.raises(PilotJobGraphInputError, match="parent endpoint"):
        build_pilot_job_graph_input(
            manifest=manifest,
            manifest_sha256=manifest_sha,
            projection=projected,
            projection_sha256=projection_sha,
            reconciliation=bad,
            reconciliation_sha256=reconciliation_sha,
        )


def test_container_executable_and_agent_vertices_cannot_be_added() -> None:
    assert {item.value for item in PilotGraphVertexType} == {
        "slurm-job",
        "slurm-step",
        "compute-node",
        "process",
    }


def test_weak_process_or_unresolved_parent_source_cannot_be_silently_dropped() -> None:
    manifest, manifest_sha, projected, projection_sha, reconciled, reconciliation_sha = _inputs()
    weakened = replace(
        projected,
        strong_process_candidates=projected.strong_process_candidates[:-1],
    )
    weakened_sha, weakened_manifest_sha = _bind_projection(manifest, weakened)
    weakened_reconciliation = replace(
        reconciled, source_projection_sha256=weakened_sha
    )
    weakened_reconciliation_sha, weakened_manifest_sha = _bind_reconciliation(
        manifest, weakened_reconciliation
    )
    with pytest.raises(PilotJobGraphInputError, match="every projected process"):
        build_pilot_job_graph_input(
            manifest=manifest,
            manifest_sha256=weakened_manifest_sha,
            projection=weakened,
            projection_sha256=weakened_sha,
            reconciliation=weakened_reconciliation,
            reconciliation_sha256=weakened_reconciliation_sha,
        )

    manifest, manifest_sha, projected, projection_sha, reconciled, reconciliation_sha = _inputs()
    unresolved = replace(
        reconciled,
        relationships=reconciled.relationships[1:],
        unresolved_process_spawns=(
            # Move the first eBPF source from a resolved relationship into the
            # reconciliation's explicit unresolved accounting.
            UnresolvedProcessSpawnSource(
                reconciled.relationships[0].ebpf_source_sequences[0],
                reconciled.relationships[0].child_process_vertex_id,
                reconciled.relationships[0].child_tgid,
            ),
        ),
        source_verified_parent_link_count=sum(
            len(item.snapshot_relation_roles)
            for item in reconciled.relationships[1:]
        ),
    )
    reconciliation_sha, manifest_sha = _bind_reconciliation(manifest, unresolved)
    with pytest.raises(PilotJobGraphInputError, match="unresolved parent"):
        build_pilot_job_graph_input(
            manifest=manifest,
            manifest_sha256=manifest_sha,
            projection=projected,
            projection_sha256=projection_sha,
            reconciliation=unresolved,
            reconciliation_sha256=reconciliation_sha,
        )


def test_recycled_job_number_has_distinct_job_and_step_identities() -> None:
    manifest, _, projection, projection_sha, reconciliation, reconciliation_sha = _inputs()
    identities = []
    for stamp in (1797300000,1797400000):
        manifest["submit_time"] = stamp
        result = build_pilot_job_graph_input(manifest=manifest,manifest_sha256=_manifest_sha256(manifest),
            projection=projection,projection_sha256=projection_sha,reconciliation=reconciliation,
            reconciliation_sha256=reconciliation_sha)
        vertices = [v for v in result.vertices if v.vertex_type in {PilotGraphVertexType.SLURM_JOB,PilotGraphVertexType.SLURM_STEP}]
        assert all(any(s.json_pointer=="/submit_time" for s in v.support_references) for v in vertices)
        identities.append({v.canonical_identity for v in vertices})
    assert identities[0].isdisjoint(identities[1])
