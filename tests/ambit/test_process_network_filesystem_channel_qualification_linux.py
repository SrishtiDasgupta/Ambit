from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

import src.ambit.process_network_filesystem_channel_qualification_linux as linux
from src.ambit.process_network_filesystem_channel_qualification_linux import (
    PROCESS_NETWORK_FILESYSTEM_CHANNEL_ADMISSION_SCHEMA_V01,
    PROCESS_NETWORK_FILESYSTEM_CHANNEL_QUALIFICATION_FAILURE_SCHEMA_V01,
    ProcessNetworkFilesystemChannelQualificationLinuxConfiguration,
    ProcessNetworkFilesystemChannelQualificationLinuxError,
    execute_process_network_filesystem_channel_qualification,
    verify_process_network_filesystem_channel_admission,
)


def _file(path: Path, payload: bytes = b"artifact") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)
    path.chmod(0o700)
    return path


def _configuration(
    tmp_path: Path,
) -> ProcessNetworkFilesystemChannelQualificationLinuxConfiguration:
    directories = {
        name: tmp_path / name
        for name in (
            "repository",
            "process-binding",
            "network-binding",
            "filesystem-binding",
            "cgroup",
        )
    }
    for directory in directories.values():
        directory.mkdir()
    return ProcessNetworkFilesystemChannelQualificationLinuxConfiguration(
        run_id="process-network-filesystem-001",
        output_directory=tmp_path / "evidence",
        cluster_name="white-lion",
        cgroup_parent=directories["cgroup"],
        cgroup_probe=_file(tmp_path / "cgroup-probe"),
        repository_root=directories["repository"],
        process_binding_root=directories["process-binding"],
        network_binding_root=directories["network-binding"],
        filesystem_binding_root=directories["filesystem-binding"],
        process_collector=_file(tmp_path / "process-collector"),
        process_bpf=_file(tmp_path / "process.bpf.o"),
        network_lifecycle_collector=_file(tmp_path / "lifecycle-collector"),
        network_lifecycle_bpf=_file(tmp_path / "lifecycle.bpf.o"),
        network_connect_collector=_file(tmp_path / "connect-collector"),
        network_connect_bpf=_file(tmp_path / "connect.bpf.o"),
        network_dns_collector=_file(tmp_path / "dns-collector"),
        network_dns_bpf=_file(tmp_path / "dns.bpf.o"),
        filesystem_collector=_file(tmp_path / "filesystem-collector"),
        filesystem_bpf=_file(tmp_path / "filesystem.bpf.o"),
        workload=_file(tmp_path / "workload"),
        runtime_identity=_file(tmp_path / "python"),
    )


def _base_admission() -> bytes:
    return (
        json.dumps(
            {
                "schema_version": "ambit.process-network-channel-admission/v0.1",
                "process_qualification_run_id": "process-qualified",
                "network_qualification_run_id": "network-qualified",
                "process_binding_manifest_sha256": "1" * 64,
                "network_binding_manifest_sha256": "2" * 64,
                "components": {
                    "process": [
                        {"role": "collector", "path": "/p", "sha256": "3" * 64}
                    ],
                    "network": [
                        {"role": "collector", "path": "/n", "sha256": "4" * 64}
                    ],
                },
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode()


def _admitted(
    configuration: ProcessNetworkFilesystemChannelQualificationLinuxConfiguration,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        linux,
        "verify_process_network_channel_admission",
        lambda _: _base_admission(),
    )
    monkeypatch.setattr(
        linux,
        "load_qualified_filesystem_channel",
        lambda **_: SimpleNamespace(qualification_run_id="filesystem-qualified"),
    )
    components = []
    for role, configured in sorted(linux._FILESYSTEM_PATHS.items()):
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
    (configuration.filesystem_binding_root / "filesystem-channel-implementation.json").write_text(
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
    )
    _file(configuration.filesystem_binding_root / "SHA256SUMS", b"manifest\n")
    for configured in linux._QUALIFICATION_PATHS.values():
        path = configuration.repository_root / configured
        if not path.exists():
            _file(path, configured.encode())


def test_admission_binds_filesystem_with_existing_two_channels(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    configuration = _configuration(tmp_path)
    _admitted(configuration, monkeypatch)

    value = json.loads(
        verify_process_network_filesystem_channel_admission(configuration)
    )

    assert (
        value["schema_version"]
        == PROCESS_NETWORK_FILESYSTEM_CHANNEL_ADMISSION_SCHEMA_V01
    )
    assert value["filesystem_qualification_run_id"] == "filesystem-qualified"
    assert set(value["components"]) == {
        "process",
        "network",
        "filesystem",
        "qualification",
    }
    assert {item["role"] for item in value["components"]["filesystem"]} == set(
        linux._FILESYSTEM_PATHS
    )
    assert {item["role"] for item in value["components"]["qualification"]} == set(
        linux._QUALIFICATION_PATHS
    )

    configuration.filesystem_collector.write_bytes(b"substituted")
    with pytest.raises(
        ProcessNetworkFilesystemChannelQualificationLinuxError,
        match="filesystem component collector disagrees",
    ):
        verify_process_network_filesystem_channel_admission(configuration)


def test_executor_retains_failure_when_admission_fails(tmp_path: Path) -> None:
    configuration = _configuration(tmp_path)

    with pytest.raises(ProcessNetworkFilesystemChannelQualificationLinuxError):
        execute_process_network_filesystem_channel_qualification(configuration)

    failure = json.loads(
        (
            Path(f"{configuration.output_directory}.partial")
            / "qualification-failure.json"
        ).read_bytes()
    )
    assert failure["schema_version"] == (
        PROCESS_NETWORK_FILESYSTEM_CHANNEL_QUALIFICATION_FAILURE_SCHEMA_V01
    )
    assert failure["run_id"] == configuration.run_id
    assert not configuration.output_directory.exists()
