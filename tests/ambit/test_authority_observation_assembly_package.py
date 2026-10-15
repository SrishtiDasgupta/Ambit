from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest

import src.ambit.authority_observation_assembly_package as assembly_module
from src.ambit.authority_observation_assembly_package import (
    AuthorityObservationAssemblyPackageError,
    materialize_authority_observation_assembly,
    verify_authority_observation_assembly,
)
from src.ambit.authority_observation_projection_package import (
    materialize_authority_observation_projection,
)
from src.ambit.storage.json_authority_operation_bindings import (
    decode_authority_operation_binding_set,
    encode_authority_operation_binding_set,
)
from src.ambit.storage.jsonl_canonical_records import encode_canonical_record
from tests.ambit.test_authority_observation_projection_package import _inputs
from tests.ambit.test_filesystem_operation_normalizer import RUN_ID
from tests.ambit.test_filesystem_process_binding import TASK_ID
from tests.ambit.test_jsonl_canonical_records import operation as canonical_operation
from tests.ambit.test_task_authority import TASK_ID as CONTRACT_TASK_ID


def _digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _projection_roots(root: Path) -> tuple[dict[str, Path], Path]:
    projector: Path | None = None
    projections: dict[str, Path] = {}
    for channel in ("canonical", "filesystem", "network"):
        channel_root = root / channel
        channel_root.mkdir()
        inputs = _inputs(channel_root, channel)
        if channel == "canonical":
            operation_payload = encode_canonical_record(
                canonical_operation(run_id=RUN_ID)
            )
            inputs["operations"].write_bytes(operation_payload)
            bindings = decode_authority_operation_binding_set(
                inputs["bindings"].read_bytes()
            )
            inputs["bindings"].write_bytes(
                encode_authority_operation_binding_set(
                    replace(
                        bindings,
                        run_id=RUN_ID,
                        source_operation_stream_sha256=_digest(operation_payload),
                    )
                )
            )
        projector = inputs["projector"]
        destination = root / f"{channel}-projection"
        materialize_authority_observation_projection(
            channel=channel,
            operation_stream=inputs["operations"],
            operation_bindings=inputs["bindings"],
            expected_operation_stream_sha256=_digest(
                inputs["operations"].read_bytes()
            ),
            expected_operation_bindings_sha256=_digest(
                inputs["bindings"].read_bytes()
            ),
            destination=destination,
            contract_task_id=CONTRACT_TASK_ID,
            task_vertex_id=TASK_ID,
            projector_path=inputs["projector"],
        )
        projections[channel] = destination
    assert projector is not None
    return projections, projector


def _assembler_path() -> Path:
    return Path(assembly_module.__file__).resolve()


def test_materializes_and_replays_three_source_projection_packages(
    tmp_path: Path,
) -> None:
    projections, projector = _projection_roots(tmp_path)
    destination = tmp_path / "authority-observation-assembly"
    created = materialize_authority_observation_assembly(
        canonical_projection=projections["canonical"],
        filesystem_projection=projections["filesystem"],
        network_projection=projections["network"],
        destination=destination,
        projector_path=projector,
        assembler_path=_assembler_path(),
    )
    replayed = verify_authority_observation_assembly(
        directory=destination,
        projector_path=projector,
        assembler_path=_assembler_path(),
    )
    assert created == replayed
    assert len(created.observations) == 3
    provenance = json.loads((destination / "provenance.json").read_bytes())
    assert provenance["run_id"] == RUN_ID
    assert provenance["contract_task_id"] == CONTRACT_TASK_ID
    assert provenance["task_vertex_id"] == TASK_ID
    assert provenance["channels"] == ["canonical", "filesystem", "network"]
    assert provenance["observation_count"] == 3
    assert created.manifest_sha256 == _digest(
        (destination / "SHA256SUMS").read_bytes()
    )
    for channel in provenance["channels"]:
        assert (destination / "source" / channel / "SHA256SUMS").is_file()


def test_replay_rejects_manifest_consistent_merged_stream_substitution(
    tmp_path: Path,
) -> None:
    projections, projector = _projection_roots(tmp_path)
    destination = tmp_path / "authority-observation-assembly"
    materialize_authority_observation_assembly(
        canonical_projection=projections["canonical"],
        filesystem_projection=projections["filesystem"],
        network_projection=projections["network"],
        destination=destination,
        projector_path=projector,
        assembler_path=_assembler_path(),
    )
    observations = destination / "authority-observations.jsonl"
    observations.write_bytes(
        observations.read_bytes().replace(b'"succeeded":true', b'"succeeded":false', 1)
    )
    payloads = {
        str(path.relative_to(destination)): path.read_bytes()
        for path in destination.rglob("*")
        if path.is_file() and path.name != "SHA256SUMS"
    }
    # Nested source manifests are payloads; only the root manifest is excluded.
    for path in (destination / "source").glob("*/SHA256SUMS"):
        payloads[str(path.relative_to(destination))] = path.read_bytes()
    (destination / "SHA256SUMS").write_text(
        "".join(
            f"{_digest(payloads[name])}  {name}\n" for name in sorted(payloads)
        ),
        encoding="ascii",
    )
    with pytest.raises(
        AuthorityObservationAssemblyPackageError, match="disagrees"
    ):
        verify_authority_observation_assembly(
            directory=destination,
            projector_path=projector,
            assembler_path=_assembler_path(),
        )


def test_creation_rejects_cross_channel_run_disagreement(tmp_path: Path) -> None:
    projections, projector = _projection_roots(tmp_path)
    provenance_path = (
        projections["network"]
        / "authority-observation-projection-provenance.json"
    )
    provenance = json.loads(provenance_path.read_bytes())
    provenance["run_id"] = "different-run"
    provenance_path.write_text(
        json.dumps(provenance, sort_keys=True, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    with pytest.raises(AuthorityObservationAssemblyPackageError):
        materialize_authority_observation_assembly(
            canonical_projection=projections["canonical"],
            filesystem_projection=projections["filesystem"],
            network_projection=projections["network"],
            destination=tmp_path / "rejected",
            projector_path=projector,
            assembler_path=_assembler_path(),
        )
    assert not (tmp_path / "rejected").exists()


def test_creation_rejects_changed_assembler_identity(tmp_path: Path) -> None:
    projections, projector = _projection_roots(tmp_path)
    fake_assembler = tmp_path / "assembler.py"
    fake_assembler.write_bytes(_assembler_path().read_bytes() + b"\n# changed\n")
    with pytest.raises(
        AuthorityObservationAssemblyPackageError, match="loaded implementation"
    ):
        materialize_authority_observation_assembly(
            canonical_projection=projections["canonical"],
            filesystem_projection=projections["filesystem"],
            network_projection=projections["network"],
            destination=tmp_path / "rejected",
            projector_path=projector,
            assembler_path=fake_assembler,
        )
