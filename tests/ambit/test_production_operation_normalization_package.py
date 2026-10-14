from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from src.ambit.production_operation_normalization_package import (
    ProductionOperationNormalizationPackageError,
    materialize_production_operation_normalization_package,
    verify_production_operation_normalization_package,
)
from src.ambit.storage.json_apptainer_invocation import (
    encode_apptainer_invocation_observation,
)
from src.ambit.storage.json_pilot_task_process_projection import (
    encode_pilot_task_process_projection,
)
from src.ambit.storage.jsonl_process_sensor_records import (
    encode_process_sensor_record,
)
from tests.ambit.test_json_pilot_task_process_projection import value as projection
from tests.ambit.test_production_operation_normalizer import (
    invocation,
    process_stream,
)


def sources(root: Path) -> tuple[Path, Path, Path, Path]:
    process = root / "process.jsonl"
    process.write_bytes(
        b"".join(encode_process_sensor_record(item) for item in process_stream())
    )
    projected = root / "task-process-projection.json"
    projected.write_bytes(encode_pilot_task_process_projection(projection()))
    apptainer = root / "apptainer-invocation.json"
    apptainer.write_bytes(encode_apptainer_invocation_observation(invocation()))
    normalizer = root / "normalizer.py"
    normalizer.write_bytes(b"normalizer implementation\n")
    return process, projected, apptainer, normalizer


def manifest(root: Path) -> bytes:
    return "".join(
        f"{hashlib.sha256(path.read_bytes()).hexdigest()}  "
        f"{path.relative_to(root).as_posix()}\n"
        for path in sorted(root.rglob("*"))
        if path.is_file() and path.name != "SHA256SUMS"
    ).encode("ascii")


def test_materializes_and_replays_complete_source_bound_package(tmp_path: Path) -> None:
    process, projected, apptainer, normalizer = sources(tmp_path)
    destination = tmp_path / "operations"

    result = materialize_production_operation_normalization_package(
        run_id=projection().run_id,
        process_stream_path=process,
        process_projection_path=projected,
        apptainer_observation_path=apptainer,
        normalizer_path=normalizer,
        destination=destination,
    )

    assert len(result.operations) == 2
    assert result.manifest_sha256 == hashlib.sha256(
        (destination / "SHA256SUMS").read_bytes()
    ).hexdigest()
    assert verify_production_operation_normalization_package(
        destination, normalizer_path=normalizer
    ) == result
    assert {path.relative_to(destination).as_posix() for path in destination.rglob("*") if path.is_file()} == {
        "SHA256SUMS",
        "operations.jsonl",
        "provenance.json",
        "source/apptainer-invocation.json",
        "source/process.jsonl",
        "source/task-process-projection.json",
    }


def test_optional_apptainer_source_yields_only_process_exec(tmp_path: Path) -> None:
    process, projected, _apptainer, normalizer = sources(tmp_path)
    result = materialize_production_operation_normalization_package(
        run_id=projection().run_id,
        process_stream_path=process,
        process_projection_path=projected,
        apptainer_observation_path=None,
        normalizer_path=normalizer,
        destination=tmp_path / "process-only",
    )
    assert len(result.operations) == 1


def test_manifest_consistent_operation_substitution_is_rejected(tmp_path: Path) -> None:
    process, projected, apptainer, normalizer = sources(tmp_path)
    destination = tmp_path / "operations"
    materialize_production_operation_normalization_package(
        run_id=projection().run_id,
        process_stream_path=process,
        process_projection_path=projected,
        apptainer_observation_path=apptainer,
        normalizer_path=normalizer,
        destination=destination,
    )
    path = destination / "operations.jsonl"
    path.write_bytes(path.read_bytes().replace(b'"outcome":"succeeded"', b'"outcome":"failed"'))
    provenance = json.loads((destination / "provenance.json").read_bytes())
    provenance["operations_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    (destination / "provenance.json").write_text(
        json.dumps(provenance, sort_keys=True, separators=(",", ":")) + "\n"
    )
    (destination / "SHA256SUMS").write_bytes(manifest(destination))

    with pytest.raises(
        ProductionOperationNormalizationPackageError,
        match="replay|disagrees",
    ):
        verify_production_operation_normalization_package(
            destination, normalizer_path=normalizer
        )


def test_symlinked_source_and_reused_destination_are_rejected(tmp_path: Path) -> None:
    process, projected, apptainer, normalizer = sources(tmp_path)
    outside = tmp_path / "outside.jsonl"
    process.rename(outside)
    process.symlink_to(outside)
    with pytest.raises(ProductionOperationNormalizationPackageError, match="non-symlink"):
        materialize_production_operation_normalization_package(
            run_id=projection().run_id,
            process_stream_path=process,
            process_projection_path=projected,
            apptainer_observation_path=apptainer,
            normalizer_path=normalizer,
            destination=tmp_path / "operations",
        )

    process.unlink()
    process.write_bytes(outside.read_bytes())
    destination = tmp_path / "existing"
    destination.mkdir()
    with pytest.raises(FileExistsError):
        materialize_production_operation_normalization_package(
            run_id=projection().run_id,
            process_stream_path=process,
            process_projection_path=projected,
            apptainer_observation_path=apptainer,
            normalizer_path=normalizer,
            destination=destination,
        )
