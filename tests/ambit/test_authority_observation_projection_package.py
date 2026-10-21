from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest

import src.ambit.authority_observation_projection as projection_module

from src.ambit.authority_observation_projection_package import (
    AuthorityObservationProjectionPackageError,
    materialize_authority_observation_projection,
    verify_authority_observation_projection,
)
from src.ambit.storage.json_filesystem_process_bindings import (
    encode_filesystem_process_binding_set,
)
from src.ambit.storage.json_network_process_bindings import (
    encode_network_process_binding_set,
)
from src.ambit.storage.json_authority_operation_bindings import (
    encode_authority_operation_binding_set,
)
from src.ambit.storage.jsonl_filesystem_operations import (
    encode_filesystem_operation_record,
)
from src.ambit.storage.jsonl_network_operations import encode_network_operation_record
from src.ambit.storage.jsonl_canonical_records import encode_canonical_record
from tests.ambit.test_authority_operation_bindings import (
    binding as authority_binding,
    binding_set as authority_binding_set,
)
from tests.ambit.test_filesystem_process_binding import (
    TASK_ID,
    bind as bind_filesystem,
    operations as filesystem_operations,
)
from tests.ambit.test_network_process_binding import (
    bind as bind_network,
    operations as network_operations,
)
from tests.ambit.test_jsonl_canonical_records import operation as canonical_operation
from tests.ambit.test_task_authority import TASK_ID as CONTRACT_TASK_ID


def _digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _inputs(root: Path, channel: str) -> dict[str, Path]:
    if channel == "canonical":
        operation = canonical_operation()
        operation_payload = encode_canonical_record(operation)
        bindings = replace(
            authority_binding_set(),
            source_operation_stream_sha256=_digest(operation_payload),
        )
        binding_payload = encode_authority_operation_binding_set(bindings)
    elif channel == "filesystem":
        operations = filesystem_operations()
        operation_payload = b"".join(
            encode_filesystem_operation_record(item) for item in operations
        )
        bindings = replace(
            bind_filesystem(operations, ()),
            source_operation_stream_sha256=_digest(operation_payload),
        )
        binding_payload = encode_filesystem_process_binding_set(bindings)
    else:
        operations = network_operations()
        operation_payload = b"".join(
            encode_network_operation_record(item) for item in operations
        )
        bindings = replace(
            bind_network(operations),
            source_operation_stream_sha256=_digest(operation_payload),
        )
        binding_payload = encode_network_process_binding_set(bindings)
    operation_path = root / f"{channel}-operations.jsonl"
    operation_path.write_bytes(operation_payload)
    binding_path = root / f"{channel}-process-bindings.json"
    binding_path.write_bytes(binding_payload)
    projector = Path(projection_module.__file__).resolve()
    return {
        "operations": operation_path,
        "bindings": binding_path,
        "projector": projector,
    }


@pytest.mark.parametrize("channel", ("canonical", "filesystem", "network"))
def test_materializes_and_replays_source_bound_projection(
    tmp_path: Path, channel: str
) -> None:
    inputs = _inputs(tmp_path, channel)
    destination = tmp_path / f"{channel}-authority-projection"
    created = materialize_authority_observation_projection(
        channel=channel,
        operation_stream=inputs["operations"],
        operation_bindings=inputs["bindings"],
        expected_operation_stream_sha256=_digest(inputs["operations"].read_bytes()),
        expected_operation_bindings_sha256=_digest(inputs["bindings"].read_bytes()),
        destination=destination,
        contract_task_id=CONTRACT_TASK_ID,
        task_vertex_id=TASK_ID,
        projector_path=inputs["projector"],
    )
    replayed = verify_authority_observation_projection(
        directory=destination,
        projector_path=inputs["projector"],
    )
    assert created == replayed
    assert len(created.observations) == 1
    assert {item.name for item in destination.iterdir()} == {
        "SHA256SUMS",
        "authority-observation-projection-provenance.json",
        "authority-observations.jsonl",
        "source-operations.jsonl",
        "source-bindings.json",
    }
    provenance = json.loads(
        (
            destination / "authority-observation-projection-provenance.json"
        ).read_bytes()
    )
    assert provenance["channel"] == channel
    assert provenance["projector_sha256"] == _digest(
        inputs["projector"].read_bytes()
    )


def test_canonical_projection_replay_uses_canonical_observation_order(
    tmp_path: Path,
) -> None:
    first = canonical_operation()
    second = replace(
        first,
        envelope=replace(
            first.envelope,
            record_id="record-sha256:" + "0" * 64,
            source_sequence=8,
            observed_monotonic_time_ns=101,
        ),
    )
    operations = (first, second)
    binding_values = (
        authority_binding(),
        authority_binding(
            operation_record_id=second.envelope.record_id,
            operation_source_sequence=8,
            operation_monotonic_time_ns=101,
        ),
    )
    projected = projection_module.project_canonical_authority_observations(
        operations=operations,
        bindings=authority_binding_set(*binding_values),
        contract_task_id=CONTRACT_TASK_ID,
        task_vertex_id=TASK_ID,
    )
    if tuple(item.record_id for item in projected) == tuple(
        sorted(item.record_id for item in projected)
    ):
        operations = tuple(reversed(operations))
        binding_values = tuple(reversed(binding_values))
    operation_payload = b"".join(
        encode_canonical_record(item) for item in operations
    )
    bindings = replace(
        authority_binding_set(*binding_values),
        source_operation_stream_sha256=_digest(operation_payload),
    )
    operation_path = tmp_path / "canonical-operations.jsonl"
    binding_path = tmp_path / "canonical-operation-bindings.json"
    operation_path.write_bytes(operation_payload)
    binding_path.write_bytes(encode_authority_operation_binding_set(bindings))
    destination = tmp_path / "canonical-authority-projection"

    created = materialize_authority_observation_projection(
        channel="canonical",
        operation_stream=operation_path,
        operation_bindings=binding_path,
        expected_operation_stream_sha256=_digest(operation_payload),
        expected_operation_bindings_sha256=_digest(binding_path.read_bytes()),
        destination=destination,
        contract_task_id=CONTRACT_TASK_ID,
        task_vertex_id=TASK_ID,
        projector_path=Path(projection_module.__file__).resolve(),
    )
    replayed = verify_authority_observation_projection(
        directory=destination,
        projector_path=Path(projection_module.__file__).resolve(),
    )

    assert created == replayed
    assert tuple(item.record_id for item in created.observations) == tuple(
        sorted(item.record_id for item in created.observations)
    )


def test_replay_rejects_manifest_consistent_observation_substitution(
    tmp_path: Path,
) -> None:
    inputs = _inputs(tmp_path, "filesystem")
    destination = tmp_path / "filesystem-authority-projection"
    materialize_authority_observation_projection(
        channel="filesystem",
        operation_stream=inputs["operations"],
        operation_bindings=inputs["bindings"],
        expected_operation_stream_sha256=_digest(inputs["operations"].read_bytes()),
        expected_operation_bindings_sha256=_digest(inputs["bindings"].read_bytes()),
        destination=destination,
        contract_task_id=CONTRACT_TASK_ID,
        task_vertex_id=TASK_ID,
        projector_path=inputs["projector"],
    )
    observations = destination / "authority-observations.jsonl"
    observations.write_bytes(
        observations.read_bytes().replace(b'"succeeded":true', b'"succeeded":false')
    )
    payloads = {
        item.name: item.read_bytes()
        for item in destination.iterdir()
        if item.name != "SHA256SUMS"
    }
    (destination / "SHA256SUMS").write_text(
        "".join(
            f"{_digest(payloads[name])}  {name}\n" for name in sorted(payloads)
        ),
        encoding="ascii",
    )
    with pytest.raises(AuthorityObservationProjectionPackageError):
        verify_authority_observation_projection(
            directory=destination,
            projector_path=inputs["projector"],
        )


def test_replay_rejects_changed_projector_identity(tmp_path: Path) -> None:
    inputs = _inputs(tmp_path, "network")
    destination = tmp_path / "network-authority-projection"
    materialize_authority_observation_projection(
        channel="network",
        operation_stream=inputs["operations"],
        operation_bindings=inputs["bindings"],
        expected_operation_stream_sha256=_digest(inputs["operations"].read_bytes()),
        expected_operation_bindings_sha256=_digest(inputs["bindings"].read_bytes()),
        destination=destination,
        contract_task_id=CONTRACT_TASK_ID,
        task_vertex_id=TASK_ID,
        projector_path=inputs["projector"],
    )
    changed_projector = tmp_path / "changed-projector.py"
    changed_projector.write_bytes(inputs["projector"].read_bytes() + b"\n# changed\n")
    with pytest.raises(AuthorityObservationProjectionPackageError):
        verify_authority_observation_projection(
            directory=destination,
            projector_path=changed_projector,
        )


def test_materializer_rejects_binding_source_digest_disagreement(
    tmp_path: Path,
) -> None:
    inputs = _inputs(tmp_path, "network")
    from src.ambit.storage.json_network_process_bindings import (
        decode_network_process_binding_set,
    )

    bindings = decode_network_process_binding_set(inputs["bindings"].read_bytes())
    inputs["bindings"].write_bytes(
        encode_network_process_binding_set(
            replace(bindings, source_operation_stream_sha256="f" * 64)
        )
    )
    with pytest.raises(
        AuthorityObservationProjectionPackageError, match="source digest"
    ):
        materialize_authority_observation_projection(
            channel="network",
            operation_stream=inputs["operations"],
            operation_bindings=inputs["bindings"],
            expected_operation_stream_sha256=_digest(inputs["operations"].read_bytes()),
            expected_operation_bindings_sha256=_digest(inputs["bindings"].read_bytes()),
            destination=tmp_path / "bad-projection",
            contract_task_id=CONTRACT_TASK_ID,
            task_vertex_id=TASK_ID,
            projector_path=inputs["projector"],
        )


def test_materializer_rejects_launcher_digest_disagreement(tmp_path: Path) -> None:
    inputs = _inputs(tmp_path, "canonical")
    with pytest.raises(
        AuthorityObservationProjectionPackageError,
        match="declared operation bindings digest disagrees",
    ):
        materialize_authority_observation_projection(
            channel="canonical",
            operation_stream=inputs["operations"],
            operation_bindings=inputs["bindings"],
            expected_operation_stream_sha256=_digest(
                inputs["operations"].read_bytes()
            ),
            expected_operation_bindings_sha256="0" * 64,
            destination=tmp_path / "rejected-projection",
            contract_task_id=CONTRACT_TASK_ID,
            task_vertex_id=TASK_ID,
            projector_path=inputs["projector"],
        )
