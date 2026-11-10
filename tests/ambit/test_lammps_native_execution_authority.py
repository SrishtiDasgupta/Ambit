from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.ambit import lammps_native_execution_authority as execution_authority
from src.ambit import lammps_native_execution_authority_cli
from src.ambit.storage.json_task_authority import encode_authority_observations
from tests.ambit.test_production_operation_normalizer import process_stream, projection
from tests.ambit.test_task_authority import observation


def _source(root: Path, name: str) -> Path:
    result = root / name
    result.mkdir()
    (result / "SHA256SUMS").write_text(f"{name}\n", encoding="ascii")
    return result


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_native_capture_supplies_all_verified_executable_digests(tmp_path: Path) -> None:
    from src.ambit.storage.json_trusted_executable_handoff import encode_trusted_executable_handoff_stream
    from src.ambit.storage.json_trusted_successful_exec import encode_trusted_successful_exec_stream
    from tests.ambit.test_trusted_successful_exec import _sources
    handoff, success = _sources()
    root = tmp_path / "nodes" / "white-lion-node3" / "executable-authority"
    root.mkdir(parents=True)
    (root / "handoff.jsonl").write_bytes(encode_trusted_executable_handoff_stream(handoff))
    (root / "successful-exec.jsonl").write_bytes(encode_trusted_successful_exec_stream(success))
    values = execution_authority._native_executable_bindings(
        native_import=tmp_path, node_name="white-lion-node3",
        process_records=process_stream(), projection=projection(),
        invocation_digests={4: "a" * 64},
    )
    assert values == {4: "a" * 64}
    with pytest.raises(execution_authority.LammpsNativeExecutionAuthorityError, match="disagrees"):
        execution_authority._native_executable_bindings(
            native_import=tmp_path, node_name="white-lion-node3",
            process_records=process_stream(), projection=projection(),
            invocation_digests={4: "b" * 64},
        )


def test_missing_paired_capture_fails_closed_instead_of_reusing_invocation_digest(tmp_path: Path) -> None:
    with pytest.raises(execution_authority.LammpsNativeExecutionAuthorityError):
        execution_authority._native_executable_bindings(
            native_import=tmp_path, node_name="white-lion-node3",
            process_records=process_stream(), projection=projection(),
            invocation_digests={4: "a" * 64},
        )


def test_creates_and_replays_native_execution_authority(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    native_import = _source(tmp_path, "native-import")
    canonicalization = _source(tmp_path, "canonicalization")
    rank_binding = _source(tmp_path, "rank-binding")
    authority_source = _source(tmp_path, "authority-source")
    normalizer = tmp_path / "normalizer.py"
    normalizer.write_text("# frozen\n", encoding="utf-8")
    observations = (observation(1), observation(2), observation(3))
    summary = {
        "schema_version": execution_authority.SCHEMA,
        "status": execution_authority.STATUS,
        "run_id": observations[0].run_id,
        "job_id": 14502,
        "step_number": 0,
        "node_count": 4,
        "rank_count": 8,
        "process_observation_count": 1,
        "container_observation_count": 1,
        "scheduler_observation_count": 1,
        "observation_count": 3,
        "unresolved_observation_count": 1,
        "unresolved_observation_counts_by_operation": {"process.execute": 1},
        "unresolved_process_executable_occurrence_count": 1,
        "unresolved_process_executable_distinct_observed_identity_count": 1,
        "unresolved_scheduler_observation_count": 1,
        "resolved_invocation_executable_count": 1,
        "authority_coverage": execution_authority.AUTHORITY_COVERAGE,
        "verification": "pass",
    }
    monkeypatch.setattr(
        execution_authority,
        "_derive",
        lambda *_args: (summary, observations),
    )
    destination = tmp_path / "execution-authority"

    created = execution_authority.create_lammps_native_execution_authority(
        native_import=native_import,
        canonicalization=canonicalization,
        rank_process_binding=rank_binding,
        authority_source=authority_source,
        scheduler_normalizer=normalizer,
        destination=destination,
        native_import_manifest_sha256=_sha(native_import / "SHA256SUMS"),
        canonicalization_manifest_sha256=_sha(canonicalization / "SHA256SUMS"),
        rank_process_binding_manifest_sha256=_sha(rank_binding / "SHA256SUMS"),
        authority_source_manifest_sha256=_sha(authority_source / "SHA256SUMS"),
        scheduler_normalizer_sha256=_sha(normalizer),
        runtime_zipapp_sha256="a" * 64,
    )
    replayed = execution_authority.verify_lammps_native_execution_authority(
        destination,
        scheduler_normalizer=normalizer,
    )

    assert created == replayed == summary
    assert (destination / "authority-observations.jsonl").read_bytes() == (
        encode_authority_observations(observations)
    )
    assert json.loads((destination / "source-binding.json").read_bytes())[
        "scheduler_normalizer"
    ] == str(normalizer)


def test_native_invocation_digest_binds_only_its_exact_exec_sequence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    projected = projection()
    digest = "9" * 64
    monkeypatch.setattr(
        execution_authority,
        "_read",
        lambda *_args, **_kwargs: b"x",
    )
    monkeypatch.setattr(
        execution_authority,
        "decode_production_native_apptainer_invocation",
        lambda _payload: SimpleNamespace(
            run_id=projected.run_id,
            cluster_name="white-lion",
            job_id=14154,
            step_number=0,
            node_name="white-lion-node3",
            global_task_id=0,
            local_task_id=0,
            task_pid=200,
            apptainer_path="/bin/worker",
            apptainer_sha256=digest,
            image_sha256="8" * 64,
            workload_argv_sha256="7" * 64,
        ),
    )

    invocations, executable_digests = execution_authority._native_invocations(
        native_import=tmp_path,
        node_name="white-lion-node3",
        local_task_ids=(0,),
        job_id=14154,
        step_number=0,
        process_records=process_stream(),
        projection=projected,
        projection_sha256="6" * 64,
        native_manifest_sha256="5" * 64,
    )

    assert len(invocations) == 1
    assert invocations[0].worker_exec_sequence == 4
    assert executable_digests == {4: digest}


def test_rejects_changed_execution_authority_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sources = [
        _source(tmp_path, name)
        for name in ("import", "canonical", "rank", "authority")
    ]
    normalizer = tmp_path / "normalizer.py"
    normalizer.write_text("# frozen\n", encoding="utf-8")
    monkeypatch.setattr(
        execution_authority,
        "_derive",
        lambda *_args: (
            {
                "schema_version": execution_authority.SCHEMA,
                "status": execution_authority.STATUS,
            },
            (),
        ),
    )
    destination = tmp_path / "execution-authority"
    execution_authority.create_lammps_native_execution_authority(
        native_import=sources[0],
        canonicalization=sources[1],
        rank_process_binding=sources[2],
        authority_source=sources[3],
        scheduler_normalizer=normalizer,
        destination=destination,
        native_import_manifest_sha256=_sha(sources[0] / "SHA256SUMS"),
        canonicalization_manifest_sha256=_sha(sources[1] / "SHA256SUMS"),
        rank_process_binding_manifest_sha256=_sha(sources[2] / "SHA256SUMS"),
        authority_source_manifest_sha256=_sha(sources[3] / "SHA256SUMS"),
        scheduler_normalizer_sha256=_sha(normalizer),
        runtime_zipapp_sha256="a" * 64,
    )
    (sources[3] / "SHA256SUMS").write_text("changed\n", encoding="ascii")

    with pytest.raises(
        execution_authority.LammpsNativeExecutionAuthorityError,
        match="source digest changed",
    ):
        execution_authority.verify_lammps_native_execution_authority(
            destination,
            scheduler_normalizer=normalizer,
        )


def test_execution_authority_cli_requires_scheduler_normalizer() -> None:
    parser = lammps_native_execution_authority_cli._parser()

    arguments = parser.parse_args(
        [
            "verify",
            "/evidence/execution-authority",
            "--scheduler-normalizer",
            "/trusted/normalizer.py",
        ]
    )

    assert arguments.destination == Path("/evidence/execution-authority")
    assert arguments.scheduler_normalizer == Path("/trusted/normalizer.py")
