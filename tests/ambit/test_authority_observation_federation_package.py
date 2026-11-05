from __future__ import annotations

import hashlib
from dataclasses import replace
from pathlib import Path

import pytest

import src.ambit.authority_observation_federation_package as federation_module
import src.ambit.authority_observation_projection as projection_module
from src.ambit.authority_observation_federation_package import (
    AuthorityObservationFederationPackageError,
    materialize_authority_observation_federation,
    verify_authority_observation_federation,
)
from src.ambit.authority_observation_projection_package import (
    materialize_authority_observation_projection,
)
from src.ambit.storage.json_authority_operation_bindings import (
    encode_authority_operation_binding_set,
)
from src.ambit.storage.jsonl_canonical_records import encode_canonical_record
from tests.ambit.test_authority_observation_projection_package import (
    CONTRACT_TASK_ID,
    TASK_ID,
    _digest,
    _inputs,
)
from tests.ambit.test_authority_operation_bindings import (
    binding as authority_binding,
    binding_set as authority_binding_set,
)
from tests.ambit.test_filesystem_operation_normalizer import RUN_ID
from tests.ambit.test_jsonl_canonical_records import operation as canonical_operation


def _projection(root: Path, channel: str, ordinal: int) -> Path:
    source = root / f"source-{ordinal}"
    source.mkdir()
    inputs = _inputs(source, channel)
    if channel == "canonical":
        operation = canonical_operation(run_id=RUN_ID)
        if ordinal > 1:
            operation = replace(
                operation,
                envelope=replace(
                    operation.envelope,
                    record_id="record-sha256:" + "0" * 63 + str(ordinal),
                    source_sequence=ordinal,
                    observed_monotonic_time_ns=100 + ordinal,
                ),
            )
        operation_payload = encode_canonical_record(operation)
        bindings = replace(
            authority_binding_set(
                authority_binding(
                    operation_record_id=operation.envelope.record_id,
                    operation_source_sequence=operation.envelope.source_sequence,
                    operation_monotonic_time_ns=(
                        operation.envelope.observed_monotonic_time_ns
                    ),
                )
            ),
            run_id=RUN_ID,
            source_operation_stream_sha256=_digest(operation_payload),
        )
        inputs["operations"].write_bytes(operation_payload)
        inputs["bindings"].write_bytes(
            encode_authority_operation_binding_set(bindings)
        )
    destination = root / f"{ordinal:03d}-{channel}"
    materialize_authority_observation_projection(
        channel=channel,
        operation_stream=inputs["operations"],
        operation_bindings=inputs["bindings"],
        expected_operation_stream_sha256=_digest(inputs["operations"].read_bytes()),
        expected_operation_bindings_sha256=_digest(inputs["bindings"].read_bytes()),
        destination=destination,
        contract_task_id=CONTRACT_TASK_ID,
        task_vertex_id=f"{TASK_ID}-partition-{ordinal}",
        projector_path=inputs["projector"],
    )
    return destination


def test_federates_repeated_channels_and_distinct_task_vertices(
    tmp_path: Path,
) -> None:
    projections = (
        _projection(tmp_path, "canonical", 1),
        _projection(tmp_path, "canonical", 2),
        _projection(tmp_path, "filesystem", 3),
        _projection(tmp_path, "network", 4),
    )
    destination = tmp_path / "federation"
    created = materialize_authority_observation_federation(
        projections=projections,
        destination=destination,
        projector_path=Path(projection_module.__file__).resolve(),
        assembler_path=Path(federation_module.__file__).resolve(),
    )
    replayed = verify_authority_observation_federation(
        directory=destination,
        projector_path=Path(projection_module.__file__).resolve(),
        assembler_path=Path(federation_module.__file__).resolve(),
    )

    assert created == replayed
    assert len(created.observations) == 4
    assert created.projection_count == 4
    assert created.channel_counts == (("canonical", 2), ("filesystem", 1), ("network", 1))
    assert created.task_vertex_count == 4
    assert created.manifest_sha256 == hashlib.sha256(
        (destination / "SHA256SUMS").read_bytes()
    ).hexdigest()


def test_federation_rejects_duplicate_projection_source(tmp_path: Path) -> None:
    projection = _projection(tmp_path, "canonical", 1)
    with pytest.raises(
        AuthorityObservationFederationPackageError,
        match="projection source is duplicated",
    ):
        materialize_authority_observation_federation(
            projections=(projection, projection),
            destination=tmp_path / "rejected",
            projector_path=Path(projection_module.__file__).resolve(),
            assembler_path=Path(federation_module.__file__).resolve(),
        )

