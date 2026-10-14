from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

import src.ambit.process_network_channel_qualification_linux as linux
from src.ambit.process_network_channel_qualification_linux import (
    PROCESS_NETWORK_CHANNEL_ADMISSION_SCHEMA_V01,
    PROCESS_NETWORK_CHANNEL_QUALIFICATION_FAILURE_SCHEMA_V01,
    ProcessNetworkChannelQualificationLinuxConfiguration,
    ProcessNetworkChannelQualificationLinuxError,
    execute_process_network_channel_qualification,
    verify_process_network_channel_admission,
)


def _file(path: Path, payload: bytes = b"artifact") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)
    path.chmod(0o700)
    return path


def _configuration(tmp_path: Path) -> ProcessNetworkChannelQualificationLinuxConfiguration:
    repository = tmp_path / "repository"
    process_binding = tmp_path / "process-binding"
    network_binding = tmp_path / "network-binding"
    cgroup = tmp_path / "cgroup"
    for directory in (repository, process_binding, network_binding, cgroup):
        directory.mkdir()
    return ProcessNetworkChannelQualificationLinuxConfiguration(
        run_id="process-network-001",
        output_directory=tmp_path / "evidence",
        cluster_name="white-lion",
        cgroup_parent=cgroup,
        cgroup_probe=_file(tmp_path / "cgroup-probe"),
        repository_root=repository,
        process_binding_root=process_binding,
        network_binding_root=network_binding,
        process_collector=_file(tmp_path / "process-collector"),
        process_bpf=_file(tmp_path / "process.bpf.o"),
        network_lifecycle_collector=_file(tmp_path / "lifecycle-collector"),
        network_lifecycle_bpf=_file(tmp_path / "lifecycle.bpf.o"),
        network_connect_collector=_file(tmp_path / "connect-collector"),
        network_connect_bpf=_file(tmp_path / "connect.bpf.o"),
        network_dns_collector=_file(tmp_path / "dns-collector"),
        network_dns_bpf=_file(tmp_path / "dns.bpf.o"),
        workload=_file(tmp_path / "workload"),
        runtime_identity=_file(tmp_path / "python"),
    )


def _component_manifest(
    configuration: ProcessNetworkChannelQualificationLinuxConfiguration,
    mappings: dict[str, str],
) -> bytes:
    components = []
    for role, configured in sorted(mappings.items()):
        path = (
            configuration.repository_root / configured
            if configured.startswith("src/")
            else getattr(configuration, configured)
        )
        if not path.exists():
            _file(path, role.encode())
        components.append(
            {
                "role": role,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
        )
    return (
        json.dumps(
            {
                "schema_version": "test",
                "identity": {"identifier": "test", "version": "1"},
                "components": components,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode()


def _admitted(
    configuration: ProcessNetworkChannelQualificationLinuxConfiguration,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        linux,
        "load_qualified_process_channel",
        lambda **_: SimpleNamespace(qualification_run_id="process-qualified"),
    )
    monkeypatch.setattr(
        linux,
        "load_qualified_network_channel",
        lambda **_: SimpleNamespace(qualification_run_id="network-qualified"),
    )
    (configuration.process_binding_root / "process-channel-implementation.json").write_bytes(
        _component_manifest(configuration, linux._PROCESS_PATHS)
    )
    (configuration.network_binding_root / "network-channel-implementation.json").write_bytes(
        _component_manifest(configuration, linux._NETWORK_PATHS)
    )
    _file(configuration.process_binding_root / "SHA256SUMS", b"process manifest\n")
    _file(configuration.network_binding_root / "SHA256SUMS", b"network manifest\n")


def test_configuration_rejects_unsafe_binding_directory(tmp_path: Path) -> None:
    configuration = _configuration(tmp_path)
    configuration.process_binding_root.rmdir()
    configuration.process_binding_root.symlink_to(configuration.network_binding_root)

    with pytest.raises(
        ProcessNetworkChannelQualificationLinuxError,
        match="process_binding_root is unsafe",
    ):
        configuration.validate()


def test_admission_binds_every_runtime_component(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    configuration = _configuration(tmp_path)
    _admitted(configuration, monkeypatch)

    payload = json.loads(verify_process_network_channel_admission(configuration))

    assert payload["schema_version"] == PROCESS_NETWORK_CHANNEL_ADMISSION_SCHEMA_V01
    assert payload["process_qualification_run_id"] == "process-qualified"
    assert payload["network_qualification_run_id"] == "network-qualified"
    assert {item["role"] for item in payload["components"]["process"]} == set(
        linux._PROCESS_PATHS
    )
    assert {item["role"] for item in payload["components"]["network"]} == set(
        linux._NETWORK_PATHS
    )

    configuration.process_collector.write_bytes(b"substituted")
    with pytest.raises(
        ProcessNetworkChannelQualificationLinuxError,
        match="process component collector disagrees",
    ):
        verify_process_network_channel_admission(configuration)


def test_executor_retains_failure_when_admission_fails(tmp_path: Path) -> None:
    configuration = _configuration(tmp_path)

    with pytest.raises(ValueError):
        execute_process_network_channel_qualification(configuration)

    failure = json.loads(
        (
            Path(f"{configuration.output_directory}.partial")
            / "qualification-failure.json"
        ).read_bytes()
    )
    assert failure["schema_version"] == (
        PROCESS_NETWORK_CHANNEL_QUALIFICATION_FAILURE_SCHEMA_V01
    )
    assert failure["run_id"] == configuration.run_id
    assert not configuration.output_directory.exists()
