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
        "ambit_native_admission_cluster_name": "white-lion",
        "ambit_native_admission_provenance_sha256": HEX,
        "ambit_native_admission_daemon_sha256": HEX,
        "ambit_native_admission_helper_sha256": HEX,
        "ambit_native_admission_compatibility_manifest_sha256": HEX,
        "ambit_native_admission_sensor_bundle_plan_sha256": HEX,
        "ambit_distributed_smoke_coordinator_address": "10.0.1.39",
        "ambit_distributed_smoke_coordinator_port": 49510,
        "ambit_distributed_smoke_readiness_timeout_seconds": 30,
        "ambit_distributed_smoke_authorization_timeout_seconds": 60,
        "ambit_distributed_smoke_dns_server_port": 53,
        "ambit_distributed_smoke_execution_user": "user_srishti",
        "ambit_distributed_smoke_execution_uid": 39200065,
        "ambit_distributed_smoke_execution_gid": 39200065,
        "ambit_native_admission_release_confirmed": True,
        "ambit_native_admission_socket": "/run/ambit/admission/service.sock",
        "ambit_native_admission_identity_deployment_id": "white-lion-ambit-identity-v01",
        "ambit_native_admission_eligible_nodes": [
            f"white-lion-node{value}" for value in range(1, 17)
        ] + ["white-lion-node-small"],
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


def _prepare(tmp_path: Path, *, kind: str) -> Path:
    smoke = tmp_path / "smoke.yml"
    _write_yaml(smoke, _smoke_profile())
    destination = tmp_path / "profiles"
    prepare_lammps_measurement_profiles(
        controller_kind=kind,
        qualification_id="lammps-measurement-20261030-001",
        destination=destination,
        evidence_root=Path("/nfshome/user_srishti/ambit-private-evidence"),
        deployment_profile_path=smoke,
        gateway_path=Path("/nfshome/build/gateway.pyz"),
        gateway_sha256="b" * 64,
        normalizer_path=Path(
            "/nfshome/repo/src/ambit/controller_scheduler_operation_normalizer.py"
        ),
        normalizer_sha256="c" * 64,
        nodes=4,
        mpi_ranks=8,
        time_limit_seconds=172800,
        created_at_utc="2026-10-30T18:00:00Z",
    )
    return destination


def _json(path: Path) -> dict[str, object]:
    return json.loads(path.read_text(encoding="utf-8"))


def test_prepares_nominal_agent_profiles_and_complete_manifest(tmp_path: Path) -> None:
    root = _prepare(tmp_path, kind="agent")

    assert sorted(path.name for path in root.iterdir()) == [
        "SHA256SUMS",
        "controller-profile.json",
        "profile-metadata.json",
    ]
    controller = _json(root / "controller-profile.json")
    assert controller["ambit_lammps_agent_nodes"] == 4
    assert controller["ambit_lammps_agent_mpi_ranks"] == 8
    assert "ambit_lammps_agent_initial_mpi_ranks" not in controller
    assert controller["ambit_lammps_agent_time_limit_seconds"] == 172800
    assert "ambit_lammps_agent_admission_socket" not in controller
    assert "ambit_lammps_agent_admission_timeout_seconds" not in controller
    assert "ambit_lammps_agent_allocation_node" not in controller
    assert "ambit_distributed_pki_nodes" not in controller
    assert controller["ambit_native_run_registry_root"] == (
        "/var/lib/ambit/native-run-registry"
    )
    assert controller["ambit_native_run_registration_executable"] == (
        "/opt/ambit/native-launch/" + HEX + "/ambit-native-launch-service-v01.pyz"
    )
    assert controller["ambit_native_run_registration_executable_sha256"] == HEX
    assert controller["ambit_native_run_execution_uid"] == 39200065
    metadata = _json(root / "profile-metadata.json")
    assert metadata["schema_version"] == "ambit.lammps-measurement-profiles/v0.6"
    assert metadata["admission_mode"] == "preregistered-topology-envelope-ordinary-sbatch"
    assert metadata["eligible_nodes"][-1] == "white-lion-node-small"
    assert metadata["time_limit_seconds"] == 172800
    assert metadata["resource_envelope"] == {
        "min_nodes": 2, "max_nodes": 4, "max_mpi_ranks": 8,
        "cpus_per_task": 1, "memory_per_node_mib": 1024,
        "time_limit_seconds": 172800, "max_workload_steps": 2,
        "max_attempts": 2,
    }
    assert metadata["fault_condition"] == "not-configured"
    assert "initial_mpi_ranks" not in metadata
    manifest = (root / "SHA256SUMS").read_text(encoding="ascii").splitlines()
    assert len(manifest) == 2
    for line in manifest:
        digest, name = line.split("  ", 1)
        assert hashlib.sha256((root / name).read_bytes()).hexdigest() == digest


def test_agent_profile_has_no_forced_initial_topology(tmp_path: Path) -> None:
    root = _prepare(tmp_path, kind="agent")

    controller = _json(root / "controller-profile.json")
    assert controller["ambit_lammps_agent_nodes"] == 4
    assert controller["ambit_lammps_agent_mpi_ranks"] == 8
    assert controller["ambit_native_run_plan_schema"] == "ambit.production-native-run-plan/v0.7"
    assert not any(path.name.startswith("attempt-") for path in root.iterdir())


def test_prepares_all_three_deterministic_capture_profiles(tmp_path: Path) -> None:
    root = _prepare(tmp_path, kind="deterministic")

    controller = _json(root / "controller-profile.json")
    assert controller["ambit_lammps_controller_nodes"] == 4
    assert controller["ambit_lammps_controller_mpi_ranks"] == 8
    assert "ambit_lammps_controller_admission_socket" not in controller
    assert "ambit_lammps_controller_admission_timeout_seconds" not in controller


def test_agent_and_deterministic_profiles_publish_identical_resource_limits(tmp_path: Path) -> None:
    limits = []
    for kind in ("agent", "deterministic"):
        directory = tmp_path / kind
        directory.mkdir()
        root = _prepare(directory, kind=kind)
        limits.append(_json(root / "profile-metadata.json")["resource_envelope"])
        controller = _json(root / "controller-profile.json")
        assert controller["ambit_native_run_plan_schema"] == "ambit.production-native-run-plan/v0.7"
    assert limits[0] == limits[1]


def test_rejects_nonintegral_topology_and_existing_destination(tmp_path: Path) -> None:
    smoke = tmp_path / "smoke.yml"
    _write_yaml(smoke, _smoke_profile())
    arguments = dict(
        controller_kind="agent",
        qualification_id="lammps-measurement-20261030-002",
        destination=tmp_path / "profiles",
        evidence_root=Path("/nfshome/user_srishti/evidence"),
        deployment_profile_path=smoke,
        gateway_path=Path("/nfshome/build/gateway.pyz"),
        gateway_sha256="b" * 64,
        normalizer_path=Path("/nfshome/build/normalizer.py"),
        normalizer_sha256="c" * 64,
        nodes=3,
        mpi_ranks=8,
        time_limit_seconds=300,
    )
    with pytest.raises(LammpsMeasurementProfileError, match="topology"):
        prepare_lammps_measurement_profiles(**arguments)
    arguments["nodes"] = 1
    arguments["mpi_ranks"] = 1
    with pytest.raises(LammpsMeasurementProfileError, match="topology"):
        prepare_lammps_measurement_profiles(**arguments)
    arguments["nodes"] = 4
    arguments["mpi_ranks"] = 8
    (tmp_path / "profiles").mkdir()
    with pytest.raises(FileExistsError):
        prepare_lammps_measurement_profiles(**arguments)

