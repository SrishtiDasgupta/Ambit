from __future__ import annotations

import hashlib
import inspect
import json
from pathlib import Path

import pytest

from src.ambit.production_native_sensor_lifecycle_cli import (
    ProductionNativeSensorLifecycleError,
    _activate,
    _profile,
    _register_rank,
)


def document() -> dict[str, object]:
    paths = {
        name: f"/opt/ambit/native-sensors/release/{name}"
        for name in (
            "supervisor_executable", "systemd_run", "systemctl",
            "activation_implementation", "cgroup_probe", "runtime_identity",
            "process_collector", "process_bpf", "filesystem_collector",
            "filesystem_bpf", "network_lifecycle_collector",
            "network_lifecycle_bpf", "network_connect_collector",
            "network_connect_bpf", "network_dns_collector", "network_dns_bpf",
            "executable_handoff_collector", "successful_exec_collector",
            "successful_exec_bpf",
        )
    }
    return {
        "schema_version": "ambit.production-native-sensor-profile/v0.3",
        "compatibility_manifest_sha256": "a" * 64,
        "sensor_bundle_plan_sha256": "b" * 64,
        "coordination_root": "/var/lib/ambit/production/distributed",
        "runtime_root": "/var/lib/ambit/production/native-node-runtime",
        "seal_root": "/var/lib/ambit/production/native-node-evidence",
        **paths,
        "supervisor_executable_sha256": "c" * 64,
        "systemd_run_sha256": "d" * 64,
        "systemctl_sha256": "e" * 64,
        "activation_implementation_sha256": "f" * 64,
        "dns_server_port": 53,
        "executable_watch_mounts": ["/", "/nfshome"],
        "executable_trust_domain": "white-lion-production",
        "executable_authority_qualification": {
            "run_id": "trusted-executable-authority-qualification-20261109-008",
            "manifest": "/opt/ambit/qualification/SHA256SUMS",
            "manifest_sha256": "7" * 64,
            "qualification": "/opt/ambit/qualification/qualification.json",
            "qualification_sha256": "8" * 64,
            "handoff_sha256": "9" * 64,
            "successful_exec_sha256": "a" * 64,
            "successful_exec_bpf_sha256": "b" * 64,
        },
        "implementation_paths": {
            "process": "implementation/process.json",
            "filesystem": "implementation/filesystem.json",
            "network": "implementation/network.json",
        },
        "channel_preconditions": [
            {"channel": channel, "path": f"/opt/ambit/preconditions/{channel}.json"}
            for channel in (
                "process-lifecycle", "filesystem", "network-service",
                "credential-context", "slurm", "apptainer",
                "device-accelerator",
            )
        ],
        "readiness_timeout_seconds": 30,
        "stop_timeout_seconds": 30,
        "snapshot_inputs": {
            "credential_classification": "/opt/ambit/snapshot-inputs/credential-classification",
            "credential_classification_sha256": "1" * 64,
            "credential_configuration": "/opt/ambit/snapshot-inputs/credential-configuration",
            "credential_configuration_sha256": "2" * 64,
            "credential_implementation": "/opt/ambit/snapshot-inputs/credential-implementation",
            "credential_implementation_sha256": "3" * 64,
            "device_configuration": "/opt/ambit/snapshot-inputs/device-configuration",
            "device_configuration_sha256": "4" * 64,
            "device_implementation": "/opt/ambit/snapshot-inputs/device-implementation",
            "device_implementation_sha256": "5" * 64,
            "scontrol": "/opt/ambit/snapshot-inputs/scontrol",
            "scontrol_sha256": "6" * 64,
        },
    }


def snapshot_document() -> dict[str, object]:
    return document()


def write(path: Path, value: dict[str, object]) -> str:
    payload = (
        json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()
    path.write_bytes(payload)
    return hashlib.sha256(payload).hexdigest()


def test_profile_requires_exact_canonical_source(tmp_path: Path) -> None:
    path = tmp_path / "profile.json"
    digest = write(path, document())
    assert _profile(path, digest, trusted_uid=path.stat().st_uid)[
        "dns_server_port"
    ] == 53

    changed = document()
    changed["unbound"] = True
    other = tmp_path / "other.json"
    other_digest = write(other, changed)
    with pytest.raises(ProductionNativeSensorLifecycleError):
        _profile(other, other_digest, trusted_uid=other.stat().st_uid)


def test_profile_accepts_exact_v03_authority_and_snapshot_inputs(tmp_path: Path) -> None:
    path = tmp_path / "profile-v03.json"
    digest = write(path, snapshot_document())

    loaded = _profile(path, digest, trusted_uid=path.stat().st_uid)

    assert loaded["snapshot_inputs"] == snapshot_document()["snapshot_inputs"]
    assert loaded["executable_watch_mounts"] == ["/", "/nfshome"]
    assert loaded["executable_authority_qualification"]["run_id"].endswith(
        "20261109-008"
    )


def test_profile_refuses_missing_or_changed_authority_qualification(
    tmp_path: Path,
) -> None:
    missing = document()
    del missing["executable_authority_qualification"]
    missing_path = tmp_path / "missing-qualification.json"
    missing_digest = write(missing_path, missing)

    with pytest.raises(ProductionNativeSensorLifecycleError):
        _profile(
            missing_path,
            missing_digest,
            trusted_uid=missing_path.stat().st_uid,
        )

    changed = document()
    changed["executable_authority_qualification"]["successful_exec_bpf_sha256"] = (
        "not-a-digest"
    )
    changed_path = tmp_path / "changed-qualification.json"
    changed_digest = write(changed_path, changed)

    with pytest.raises(ProductionNativeSensorLifecycleError):
        _profile(
            changed_path,
            changed_digest,
            trusted_uid=changed_path.stat().st_uid,
        )


def test_profile_rejects_unreleased_legacy_schema(tmp_path: Path) -> None:
    value = document()
    value["schema_version"] = "ambit.production-native-sensor-profile/v0.2"
    path = tmp_path / "legacy.json"
    digest = write(path, value)

    with pytest.raises(ProductionNativeSensorLifecycleError):
        _profile(path, digest, trusted_uid=path.stat().st_uid)


def test_activation_publishes_a_fork_bound_subject_without_topology_claim() -> None:
    source = inspect.getsource(_activate)
    assert "publish_production_slurm_activation_subject(" in source
    assert "write_production_runtime_subject(" not in source
    assert source.count("production_native_step_node_root(") == 2
    assert "arguments.expected_task_count // len(nodes)" in source
    assert "ambit.production-distributed-node-service/v0.7" in source
    assert "TrustedExecutableAuthorityRuntimeTemplate(" in source
    assert "workload_image_sha256=arguments.workload_image_sha256" in source
    assert "snapshot_inputs=ProductionNativeSnapshotInputs(" in source


def test_later_rank_registration_publishes_a_distinct_root_observation() -> None:
    source = inspect.getsource(_register_rank)
    assert "publish_production_slurm_rank_subject(" in source
    assert "local_task_id" in source
    assert "task_pid" in source
    assert "register_production_distributed_node_supervisor" in source
