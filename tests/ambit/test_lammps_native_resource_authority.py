from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.ambit import lammps_native_resource_authority as resource_authority
from src.ambit import lammps_native_resource_authority_cli
from src.ambit.storage.json_task_authority import encode_authority_observations
from tests.ambit.test_task_authority import observation


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_creates_and_replays_topology_generic_resource_authority(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    canonicalization = tmp_path / "canonicalization"
    rank_binding = tmp_path / "rank-binding"
    canonicalization.mkdir()
    rank_binding.mkdir()
    (canonicalization / "SHA256SUMS").write_bytes(b"canonicalization\n")
    (rank_binding / "SHA256SUMS").write_bytes(b"rank binding\n")
    observations = (observation(1), observation(2))
    summary = {
        "schema_version": resource_authority.SCHEMA,
        "status": resource_authority.STATUS,
        "run_id": observations[0].run_id,
        "job_id": 14502,
        "step_number": 0,
        "node_count": 4,
        "rank_count": 8,
        "filesystem_operation_count": 1,
        "network_operation_count": 1,
        "observation_count": 2,
        "unresolved_observation_count": 0,
        "authority_coverage": resource_authority.AUTHORITY_COVERAGE,
        "verification": "pass",
    }
    monkeypatch.setattr(
        resource_authority,
        "_derive",
        lambda _canonicalization, _rank_binding: (summary, observations),
    )
    destination = tmp_path / "resource-authority"

    created = resource_authority.create_lammps_native_resource_authority(
        canonicalization=canonicalization,
        rank_process_binding=rank_binding,
        destination=destination,
        canonicalization_manifest_sha256=_sha(
            canonicalization / "SHA256SUMS"
        ),
        rank_process_binding_manifest_sha256=_sha(
            rank_binding / "SHA256SUMS"
        ),
        runtime_zipapp_sha256="a" * 64,
    )
    replayed = resource_authority.verify_lammps_native_resource_authority(
        destination
    )

    assert created == replayed == summary
    assert (destination / "authority-observations.jsonl").read_bytes() == (
        encode_authority_observations(observations)
    )
    assert set(json.loads((destination / "source-binding.json").read_bytes())) == {
        "canonicalization",
        "canonicalization_manifest_sha256",
        "rank_process_binding",
        "rank_process_binding_manifest_sha256",
        "runtime_zipapp_sha256",
        "schema_version",
    }


def test_derives_every_scheduler_selected_node_and_rank(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_id = observation().run_id
    nodes = ("node-1", "node-2")
    canonical = {
        "status": "native-streams-canonicalized-binding-pending",
        "run_id": run_id,
        "job_id": 14502,
        "step_number": 0,
        "node_count": 2,
        "task_identity_count": 3,
        "channels": [{"node_name": node} for node in nodes],
    }
    ranks = {
        "status": "native-rank-processes-bound-applicability-pending",
        "run_id": run_id,
        "job_id": 14502,
        "step_number": 0,
        "node_count": 2,
        "rank_count": 3,
        "nodes": [
            {
                "node_name": "node-1",
                "rank_bindings": [
                    {"local_task_id": 0},
                    {"local_task_id": 1},
                ],
            },
            {
                "node_name": "node-2",
                "rank_bindings": [{"local_task_id": 0}],
            },
        ],
    }
    projection = SimpleNamespace(
        run_id=run_id,
        task_vertices=(
            SimpleNamespace(task_vertex_id="task-1"),
            SimpleNamespace(task_vertex_id="task-2"),
        ),
    )
    monkeypatch.setattr(
        resource_authority,
        "verify_lammps_native_stream_canonicalization",
        lambda _path: canonical,
    )
    monkeypatch.setattr(
        resource_authority,
        "verify_lammps_native_rank_process_binding",
        lambda _path: ranks,
    )
    monkeypatch.setattr(resource_authority, "_read", lambda *_args, **_kwargs: b"x")
    monkeypatch.setattr(resource_authority, "decode_process_sensor_stream", lambda _: ())
    monkeypatch.setattr(
        resource_authority,
        "decode_pilot_task_process_projection",
        lambda _: projection,
    )
    monkeypatch.setattr(resource_authority, "decode_filesystem_sensor_stream", lambda _: ())
    monkeypatch.setattr(resource_authority, "decode_network_sensor_stream", lambda _: ())
    monkeypatch.setattr(
        resource_authority,
        "normalize_filesystem_open_operations",
        lambda **_kwargs: (object(),),
    )
    monkeypatch.setattr(
        resource_authority, "normalize_network_operations", lambda **_kwargs: (object(),)
    )
    monkeypatch.setattr(
        resource_authority, "encode_filesystem_operation_record", lambda _: b"fs\n"
    )
    monkeypatch.setattr(
        resource_authority, "encode_network_operation_record", lambda _: b"net\n"
    )
    monkeypatch.setattr(
        resource_authority,
        "bind_filesystem_operations_to_processes",
        lambda **_kwargs: object(),
    )
    monkeypatch.setattr(
        resource_authority,
        "bind_network_operations_to_processes",
        lambda **_kwargs: object(),
    )
    counter = iter(range(1, 6))
    project = lambda **_kwargs: (observation(next(counter)),)  # noqa: E731
    monkeypatch.setattr(
        resource_authority,
        "project_filesystem_authority_observations_for_task_vertices",
        project,
    )
    monkeypatch.setattr(
        resource_authority,
        "project_network_authority_observations_for_task_vertices",
        project,
    )

    summary, observations = resource_authority._derive(tmp_path, tmp_path)

    assert summary["node_count"] == 2
    assert summary["rank_count"] == 3
    assert summary["filesystem_operation_count"] == 2
    assert summary["network_operation_count"] == 3
    assert summary["observation_count"] == 5
    assert len(observations) == 5


def test_rejects_changed_upstream_manifest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    canonicalization = tmp_path / "canonicalization"
    rank_binding = tmp_path / "rank-binding"
    canonicalization.mkdir()
    rank_binding.mkdir()
    (canonicalization / "SHA256SUMS").write_bytes(b"canonicalization\n")
    (rank_binding / "SHA256SUMS").write_bytes(b"rank binding\n")
    monkeypatch.setattr(
        resource_authority,
        "_derive",
        lambda *_args: (
            {
                "schema_version": resource_authority.SCHEMA,
                "status": resource_authority.STATUS,
            },
            (),
        ),
    )
    destination = tmp_path / "resource-authority"
    resource_authority.create_lammps_native_resource_authority(
        canonicalization=canonicalization,
        rank_process_binding=rank_binding,
        destination=destination,
        canonicalization_manifest_sha256=_sha(
            canonicalization / "SHA256SUMS"
        ),
        rank_process_binding_manifest_sha256=_sha(
            rank_binding / "SHA256SUMS"
        ),
        runtime_zipapp_sha256="a" * 64,
    )
    (canonicalization / "SHA256SUMS").write_bytes(b"changed\n")

    with pytest.raises(
        resource_authority.LammpsNativeResourceAuthorityError,
        match="source manifest changed",
    ):
        resource_authority.verify_lammps_native_resource_authority(destination)


def test_cli_exposes_create_and_verify_commands() -> None:
    parser = lammps_native_resource_authority_cli._parser()

    create = parser.parse_args(
        [
            "create",
            "/source/canonicalization",
            "/source/rank-binding",
            "/destination",
            "--canonicalization-manifest-sha256",
            "a" * 64,
            "--rank-process-binding-manifest-sha256",
            "b" * 64,
            "--runtime-zipapp-sha256",
            "c" * 64,
        ]
    )
    verify = parser.parse_args(["verify", "/destination"])

    assert create.command == "create"
    assert verify.command == "verify"

