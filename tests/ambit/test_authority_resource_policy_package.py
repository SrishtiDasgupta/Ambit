from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.authority_observation_projection import (
    project_filesystem_authority_observations,
)
from src.ambit.authority_resource_policy_package import (
    AuthorityResourcePolicyPackageError,
    create_authority_resource_policy_package,
    verify_authority_resource_policy_package,
)
from src.ambit.dynamic_authority_binding_package import (
    create_dynamic_authority_binding_package,
)
from src.ambit.identifiers import canonical_record_id
from src.ambit.schemas.filesystem_operation_records import (
    FILESYSTEM_OPERATION_SCHEMA_V02,
    filesystem_open_operation_identity_content,
)
from src.ambit.schemas.filesystem_sensor_records import FilesystemPathObservation
from src.ambit.storage.json_task_authority import encode_authority_observations
from src.ambit.storage.jsonl_filesystem_operations import (
    encode_filesystem_operation_record,
)
from tests.ambit.test_authority_observation_projection import (
    TASK_ID,
    bind_filesystem,
    filesystem_operations,
)
from tests.ambit.test_dynamic_authority_binding_package import _inputs
from tests.ambit.test_filesystem_process_binding import (
    projection as filesystem_projection,
)


ROOT = Path(__file__).resolve().parents[2]
BINDING_IMPLEMENTATION = ROOT / "src/ambit/dynamic_authority_binding_package.py"
RESOLVER = ROOT / "src/ambit/authority_resource_policy.py"
PACKAGE_IMPLEMENTATION = ROOT / "src/ambit/authority_resource_policy_package.py"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _fixture(tmp_path: Path) -> tuple[Path, Path, Path, Path]:
    plan, policy, contract, inputs = _inputs(tmp_path)
    binding_package = tmp_path / "dynamic-package"
    create_dynamic_authority_binding_package(
        binding_plan=plan,
        resource_policy=policy,
        task_contract=contract,
        trusted_inputs=inputs,
        runtime_implementation=BINDING_IMPLEMENTATION,
        destination=binding_package,
        binding_plan_sha256=_sha(plan),
        resource_policy_sha256=_sha(policy),
        task_contract_sha256=_sha(contract),
        trusted_inputs_sha256=_sha(inputs),
        runtime_implementation_sha256=_sha(BINDING_IMPLEMENTATION),
    )

    source = filesystem_operations()[0]
    changed_path = FilesystemPathObservation(
        resolution=source.resource.reference.path.resolution,
        path=b"/scratch/run/input.csv",
        dirfd=source.resource.reference.path.dirfd,
        truncated=False,
    )
    operation = replace(
        source,
        resource=replace(
            source.resource,
            reference=replace(source.resource.reference, path=changed_path),
        ),
    )
    record_id = canonical_record_id(
        schema_version=FILESYSTEM_OPERATION_SCHEMA_V02,
        producer_version=operation.envelope.producer_version,
        content=filesystem_open_operation_identity_content(
            initiator=operation.initiator,
            resource=operation.resource,
            outcome=operation.outcome.value,
            native_errno=operation.native_errno,
            access_modes=tuple(item.value for item in operation.access_modes),
            source_observation=operation.source_observation,
            boot_ns=operation.envelope.observed_monotonic_time_ns,
            source_host=operation.envelope.source_host,
            source_sequence=operation.envelope.source_sequence,
        ),
        evidence=operation.envelope.raw_evidence_references,
    )
    operation = replace(
        operation,
        envelope=replace(
            operation.envelope,
            record_id=record_id,
            run_id="run-001",
        ),
    )
    operations = (operation,)
    observations = project_filesystem_authority_observations(
        operations=operations,
        bindings=bind_filesystem(
            operations,
            (),
            process_projection=replace(
                filesystem_projection(),
                run_id="run-001",
            ),
        ),
        contract_task_id="task:scientific:v1",
        task_vertex_id=TASK_ID,
    )
    operation_root = tmp_path / "operations"
    stream = operation_root / "nodes/node-1/filesystem.jsonl"
    stream.parent.mkdir(parents=True)
    stream.write_bytes(encode_filesystem_operation_record(operation))
    index = {
        "schema_version": "ambit.normalized-resource-operation-set/v0.1",
        "run_id": operation.envelope.run_id,
        "task_id": "task:scientific:v1",
        "streams": [
            {
                "channel": "filesystem",
                "node_name": "node-1",
                "local_task_id": None,
                "path": "nodes/node-1/filesystem.jsonl",
                "sha256": _sha(stream),
                "operation_count": 1,
            }
        ],
    }
    (operation_root / "index.json").write_text(
        json.dumps(index, sort_keys=True, separators=(",", ":")) + "\n"
    )
    names = ("index.json", "nodes/node-1/filesystem.jsonl")
    (operation_root / "SHA256SUMS").write_text(
        "".join(f"{_sha(operation_root / name)}  {name}\n" for name in names)
    )
    observation_path = tmp_path / "authority-observations.jsonl"
    observation_path.write_bytes(encode_authority_observations(observations))
    return operation_root, observation_path, policy, binding_package


def test_resolves_typed_resources_and_replays_exact_package(tmp_path: Path) -> None:
    operation_root, observations, policy, binding_package = _fixture(tmp_path)
    destination = tmp_path / "policy-package"

    created = create_authority_resource_policy_package(
        operation_root=operation_root,
        operation_manifest_sha256=_sha(operation_root / "SHA256SUMS"),
        observations=observations,
        observations_sha256=_sha(observations),
        resource_policy=policy,
        dynamic_bindings=binding_package / "dynamic-bindings.json",
        resolver=RESOLVER,
        package_implementation=PACKAGE_IMPLEMENTATION,
        destination=destination,
        resource_policy_sha256=_sha(policy),
        dynamic_bindings_sha256=_sha(binding_package / "dynamic-bindings.json"),
        resolver_sha256=_sha(RESOLVER),
        package_implementation_sha256=_sha(PACKAGE_IMPLEMENTATION),
    )

    assert verify_authority_resource_policy_package(destination) == created
    assert created["verification"] == "pass"
    assert created["status"] == "resource-policy-resolved-federation-pending"
    assert created["disposition_counts"]["matched"] == 1
    assert created["disposition_counts"] == {
        "ambiguous": 0,
        "matched": 1,
        "outside-policy": 0,
        "unresolved-evidence": 0,
    }
    assert created["nonmatched_count"] == 0
    resolutions = destination.joinpath(
        "resource-policy-resolutions.jsonl"
    ).read_text()
    assert '"disposition":"matched"' in resolutions
    projected = destination.joinpath("authority-observations.jsonl").read_text()
    assert "authority-file-scope:task-files" in projected
    assert '"resource-policy-disposition","matched"' in projected


def test_replay_rejects_changed_normalized_operation(tmp_path: Path) -> None:
    operation_root, observations, policy, binding_package = _fixture(tmp_path)
    destination = tmp_path / "policy-package"
    create_authority_resource_policy_package(
        operation_root=operation_root,
        operation_manifest_sha256=_sha(operation_root / "SHA256SUMS"),
        observations=observations,
        observations_sha256=_sha(observations),
        resource_policy=policy,
        dynamic_bindings=binding_package / "dynamic-bindings.json",
        resolver=RESOLVER,
        package_implementation=PACKAGE_IMPLEMENTATION,
        destination=destination,
        resource_policy_sha256=_sha(policy),
        dynamic_bindings_sha256=_sha(binding_package / "dynamic-bindings.json"),
        resolver_sha256=_sha(RESOLVER),
        package_implementation_sha256=_sha(PACKAGE_IMPLEMENTATION),
    )
    stream = operation_root / "nodes/node-1/filesystem.jsonl"
    stream.write_bytes(stream.read_bytes() + b"\n")

    with pytest.raises(
        AuthorityResourcePolicyPackageError,
        match="operation set replay disagrees",
    ):
        verify_authority_resource_policy_package(destination)
