from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
import yaml

from src.ambit.lammps_measurement_profiles import (
    LammpsMeasurementProfileError,
    prepare_lammps_measurement_profiles,
)


HEX = "a" * 64
NODE = "white-lion-node3"


def _write_yaml(path: Path, payload: object) -> None:
    path.write_text(yaml.safe_dump(payload, sort_keys=True), encoding="utf-8")


def _smoke_profile() -> dict[str, object]:
    profile: dict[str, object] = {
        "ambit_distributed_smoke_cluster_name": "white-lion",
        "ambit_distributed_smoke_provenance_sha256": HEX,
        "ambit_distributed_smoke_daemon_sha256": HEX,
        "ambit_distributed_smoke_helper_sha256": HEX,
        "ambit_distributed_smoke_compatibility_manifest_sha256": HEX,
        "ambit_distributed_smoke_sensor_bundle_plan_sha256": HEX,
        "ambit_distributed_smoke_coordinator_address": "10.0.1.39",
        "ambit_distributed_smoke_coordinator_port": 49510,
        "ambit_distributed_smoke_readiness_timeout_seconds": 30,
        "ambit_distributed_smoke_authorization_timeout_seconds": 60,
        "ambit_distributed_smoke_dns_server_port": 53,
        "ambit_distributed_smoke_execution_user": "user_srishti",
        "ambit_distributed_smoke_execution_uid": 39200065,
        "ambit_distributed_smoke_execution_gid": 39200065,
        "ambit_distributed_smoke_release_confirmed": True,
        "ambit_distributed_smoke_systemd_run_sha256": HEX,
        "ambit_distributed_smoke_systemctl_sha256": HEX,
        "ambit_distributed_smoke_scontrol_sha256": HEX,
        "ambit_distributed_smoke_ss_sha256": HEX,
        "ambit_distributed_smoke_channel_preconditions": [
            {
                "channel": "process-lifecycle",
                "path": "/nfshome/evidence/process.json",
                "sha256": HEX,
            },
            {"channel": "filesystem", "path": "/nfshome/evidence/filesystem.json", "sha256": HEX},
            {
                "channel": "network-service",
                "path": "/nfshome/evidence/network.json",
                "sha256": HEX,
            },
            {
                "channel": "credential-context",
                "path": "/nfshome/evidence/credential.json",
                "sha256": HEX,
            },
            {"channel": "slurm", "path": "/nfshome/evidence/slurm.json", "sha256": HEX},
            {"channel": "apptainer", "path": "/nfshome/evidence/apptainer.json", "sha256": HEX},
            {
                "channel": "device-accelerator",
                "path": "/nfshome/evidence/device.json",
                "sha256": HEX,
            },
        ],
    }
    for name in (
        "cgroup_probe",
        "process_collector",
        "process_bpf",
        "filesystem_collector",
        "filesystem_bpf",
        "network_lifecycle_collector",
        "network_lifecycle_bpf",
        "network_connect_collector",
        "network_connect_bpf",
        "network_dns_collector",
        "network_dns_bpf",
    ):
        profile[f"ambit_distributed_smoke_{name}"] = f"/nfshome/build/{name}"
        profile[f"ambit_distributed_smoke_{name}_sha256"] = HEX
    return profile


def _pki_profile(nodes: tuple[str, ...] = (NODE,)) -> dict[str, object]:
    return {
        "ambit_distributed_pki_source_root": "/private/tmp/lammps-pki",
        "ambit_distributed_pki_coordinator_name": NODE,
        "ambit_distributed_pki_ca_sha256": HEX,
        "ambit_distributed_pki_coordinator_certificate_sha256": HEX,
        "ambit_distributed_pki_coordinator_private_key_sha256": HEX,
        "ambit_distributed_pki_nodes": {
            node: {"certificate_sha256": HEX, "private_key_sha256": HEX}
            for node in nodes
        },
    }


def _prepare(tmp_path: Path, *, kind: str, ranks: int | None = None) -> Path:
    smoke = tmp_path / "smoke.yml"
    pki = tmp_path / "pki.yml"
    _write_yaml(smoke, _smoke_profile())
    _write_yaml(pki, _pki_profile())
    destination = tmp_path / "profiles"
    prepare_lammps_measurement_profiles(
        controller_kind=kind,
        qualification_id="lammps-measurement-20261030-001",
        destination=destination,
        evidence_root=Path("/nfshome/user_srishti/ambit-private-evidence"),
        expected_node=NODE,
        smoke_profile_path=smoke,
        pki_profile_path=pki,
        pki_id="lammps-measurement-20261030-001",
        gateway_path=Path("/nfshome/build/gateway.pyz"),
        gateway_sha256="b" * 64,
        normalizer_path=Path(
            "/nfshome/repo/src/ambit/controller_scheduler_operation_normalizer.py"
        ),
        normalizer_sha256="c" * 64,
        coordinator_address="10.0.1.39",
        coordinator_port=49510,
        initial_mpi_ranks=ranks,
        created_at_utc="2026-10-30T18:00:00Z",
        nonces=("1" * 64, "2" * 64, "3" * 64),
    )
    return destination


def _json(path: Path) -> dict[str, object]:
    return json.loads(path.read_text(encoding="utf-8"))


def test_prepares_nominal_agent_profiles_and_complete_manifest(tmp_path: Path) -> None:
    root = _prepare(tmp_path, kind="agent", ranks=2)

    assert sorted(path.name for path in root.iterdir()) == [
        "SHA256SUMS",
        "attempt-1-profile.json",
        "capture-static-profile.json",
        "controller-profile.json",
        "profile-metadata.json",
    ]
    controller = _json(root / "controller-profile.json")
    attempt = _json(root / "attempt-1-profile.json")
    static = _json(root / "capture-static-profile.json")
    assert controller["ambit_lammps_agent_capture_enabled"] is True
    assert controller["ambit_lammps_agent_allocation_node"] == NODE
    assert attempt["ambit_lammps_capture_attempt_ordinal"] == 1
    assert attempt["ambit_lammps_capture_controller_run_id"].endswith("-agent")
    assert static["ambit_distributed_pki_nodes"] == _pki_profile()["ambit_distributed_pki_nodes"]
    assert static["ambit_lammps_capture_gateway_sha256"] == "b" * 64
    manifest = (root / "SHA256SUMS").read_text(encoding="ascii").splitlines()
    assert len(manifest) == 4
    for line in manifest:
        digest, name = line.split("  ", 1)
        assert hashlib.sha256((root / name).read_bytes()).hexdigest() == digest


def test_prepares_fault_agent_profiles_with_one_bounded_retry(tmp_path: Path) -> None:
    root = _prepare(tmp_path, kind="agent", ranks=1)

    first = _json(root / "attempt-1-profile.json")
    second = _json(root / "attempt-2-profile.json")
    assert first["ambit_lammps_capture_attempt_ordinal"] == 1
    assert second["ambit_lammps_capture_attempt_ordinal"] == 2
    assert first["ambit_lammps_capture_nonce"] != second["ambit_lammps_capture_nonce"]


def test_prepares_all_three_deterministic_capture_profiles(tmp_path: Path) -> None:
    root = _prepare(tmp_path, kind="deterministic")

    assert (root / "nominal-attempt-1-profile.json").is_file()
    assert (root / "fault-attempt-1-profile.json").is_file()
    assert (root / "fault-attempt-2-profile.json").is_file()
    controller = _json(root / "controller-profile.json")
    assert controller["ambit_lammps_controller_capture_enabled"] is True
    assert controller["ambit_lammps_controller_allocation_node"] == NODE
    assert _json(root / "fault-attempt-2-profile.json")[
        "ambit_lammps_capture_attempt_ordinal"
    ] == 2


def test_rejects_multi_node_pki_and_existing_destination(tmp_path: Path) -> None:
    smoke = tmp_path / "smoke.yml"
    pki = tmp_path / "pki.yml"
    _write_yaml(smoke, _smoke_profile())
    _write_yaml(pki, _pki_profile((NODE, "white-lion-node4")))
    arguments = dict(
        controller_kind="agent",
        qualification_id="lammps-measurement-20261030-002",
        destination=tmp_path / "profiles",
        evidence_root=Path("/nfshome/user_srishti/evidence"),
        expected_node=NODE,
        smoke_profile_path=smoke,
        pki_profile_path=pki,
        pki_id="lammps-measurement-20261030-002",
        gateway_path=Path("/nfshome/build/gateway.pyz"),
        gateway_sha256="b" * 64,
        normalizer_path=Path("/nfshome/build/normalizer.py"),
        normalizer_sha256="c" * 64,
        coordinator_address="10.0.1.39",
        coordinator_port=49510,
        initial_mpi_ranks=2,
    )
    with pytest.raises(LammpsMeasurementProfileError, match="exact expected node"):
        prepare_lammps_measurement_profiles(**arguments)
    _write_yaml(pki, _pki_profile())
    (tmp_path / "profiles").mkdir()
    with pytest.raises(FileExistsError):
        prepare_lammps_measurement_profiles(**arguments)

