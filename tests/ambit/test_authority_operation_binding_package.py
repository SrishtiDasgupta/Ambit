from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from src.ambit.authority_operation_binding_package import (
    AuthorityOperationBindingPackageError,
    materialize_authority_operation_binding_package,
    verify_authority_operation_binding_package,
)
from src.ambit.production_operation_normalizer import (
    normalize_production_operations,
)
from src.ambit.storage.json_pilot_task_process_projection import (
    encode_pilot_task_process_projection,
)
from src.ambit.storage.jsonl_canonical_records import encode_canonical_record
from tests.ambit.test_json_pilot_task_process_projection import value as projection
from tests.ambit.test_production_operation_normalizer import (
    invocation,
    process_stream,
)


ROOT = Path(__file__).resolve().parents[2]


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sources(root: Path) -> tuple[Path, Path, Path]:
    projected = projection()
    operations = normalize_production_operations(
        run_id=projected.run_id,
        process_records=process_stream(),
        process_projection=projected,
        apptainer_invocations=(invocation(),),
        process_artifact_id="process-lifecycle-stream",
        projection_artifact_id="task-process-projection",
        apptainer_artifact_id="apptainer-invocation-observation",
    )
    operation_path = root / "operations.jsonl"
    operation_path.write_bytes(
        b"".join(encode_canonical_record(item) for item in operations)
    )
    projection_path = root / "task-process-projection.json"
    projection_path.write_bytes(
        encode_pilot_task_process_projection(projected)
    )
    binder = root / "authority_operation_binding.py"
    binder.write_bytes(
        (ROOT / "src/ambit/authority_operation_binding.py").read_bytes()
    )
    return operation_path, projection_path, binder


def manifest(root: Path) -> bytes:
    return "".join(
        f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n"
        for path in sorted(root.iterdir())
        if path.is_file() and path.name != "SHA256SUMS"
    ).encode("ascii")


def test_materializes_and_replays_source_bound_bindings(tmp_path: Path) -> None:
    operations, projected, binder = sources(tmp_path)
    destination = tmp_path / "bindings"

    result = materialize_authority_operation_binding_package(
        operation_stream=operations,
        task_projection=projected,
        expected_operation_stream_sha256=digest(operations),
        expected_task_projection_sha256=digest(projected),
        binder_path=binder,
        destination=destination,
    )

    assert len(result.bindings.bindings) == 2
    assert len(result.support.supports) == 2
    assert verify_authority_operation_binding_package(
        directory=destination, binder_path=binder
    ) == result
    assert {path.name for path in destination.iterdir()} == {
        "SHA256SUMS",
        "authority-operation-binding-provenance.json",
        "authority-operation-binding-support.json",
        "authority-operation-bindings.json",
        "source-operations.jsonl",
        "source-task-process-projection.json",
    }


def test_manifest_consistent_binding_substitution_is_rejected(
    tmp_path: Path,
) -> None:
    operations, projected, binder = sources(tmp_path)
    destination = tmp_path / "bindings"
    materialize_authority_operation_binding_package(
        operation_stream=operations,
        task_projection=projected,
        expected_operation_stream_sha256=digest(operations),
        expected_task_projection_sha256=digest(projected),
        binder_path=binder,
        destination=destination,
    )
    path = destination / "authority-operation-bindings.json"
    document = json.loads(path.read_bytes())
    document["bindings"][0]["reason"] = "substituted"
    path.write_text(
        json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    (destination / "SHA256SUMS").write_bytes(manifest(destination))

    with pytest.raises(
        AuthorityOperationBindingPackageError,
        match="replay disagrees",
    ):
        verify_authority_operation_binding_package(
            directory=destination, binder_path=binder
        )


def test_declared_source_digest_mismatch_is_rejected(tmp_path: Path) -> None:
    operations, projected, binder = sources(tmp_path)

    with pytest.raises(
        AuthorityOperationBindingPackageError,
        match="operation stream digest disagrees",
    ):
        materialize_authority_operation_binding_package(
            operation_stream=operations,
            task_projection=projected,
            expected_operation_stream_sha256="0" * 64,
            expected_task_projection_sha256=digest(projected),
            binder_path=binder,
            destination=tmp_path / "bindings",
        )


def test_wrong_loaded_binder_and_symlinked_source_are_rejected(
    tmp_path: Path,
) -> None:
    operations, projected, binder = sources(tmp_path)
    binder.write_text("not the loaded binder\n", encoding="utf-8")
    with pytest.raises(
        AuthorityOperationBindingPackageError,
        match="loaded implementation",
    ):
        materialize_authority_operation_binding_package(
            operation_stream=operations,
            task_projection=projected,
            expected_operation_stream_sha256=digest(operations),
            expected_task_projection_sha256=digest(projected),
            binder_path=binder,
            destination=tmp_path / "wrong-binder",
        )

    binder.write_bytes(
        (ROOT / "src/ambit/authority_operation_binding.py").read_bytes()
    )
    outside = tmp_path / "outside.jsonl"
    operations.rename(outside)
    operations.symlink_to(outside)
    with pytest.raises(
        AuthorityOperationBindingPackageError,
        match="non-symlink",
    ):
        materialize_authority_operation_binding_package(
            operation_stream=operations,
            task_projection=projected,
            expected_operation_stream_sha256=digest(outside),
            expected_task_projection_sha256=digest(projected),
            binder_path=binder,
            destination=tmp_path / "symlinked",
        )


def test_existing_final_or_partial_destination_is_never_reused(
    tmp_path: Path,
) -> None:
    operations, projected, binder = sources(tmp_path)
    destination = tmp_path / "bindings"
    destination.mkdir()
    with pytest.raises(FileExistsError):
        materialize_authority_operation_binding_package(
            operation_stream=operations,
            task_projection=projected,
            expected_operation_stream_sha256=digest(operations),
            expected_task_projection_sha256=digest(projected),
            binder_path=binder,
            destination=destination,
        )
    destination.rmdir()
    (tmp_path / "bindings.partial").mkdir()
    with pytest.raises(FileExistsError):
        materialize_authority_operation_binding_package(
            operation_stream=operations,
            task_projection=projected,
            expected_operation_stream_sha256=digest(operations),
            expected_task_projection_sha256=digest(projected),
            binder_path=binder,
            destination=destination,
        )
