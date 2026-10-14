from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.ambit.network_channel_qualification_linux import (
    NETWORK_CHANNEL_QUALIFICATION_FAILURE_SCHEMA_V01,
    NetworkChannelQualificationLinuxConfiguration,
    NetworkChannelQualificationLinuxError,
    _QUERY,
    _recursive_bindings,
    dns_response,
    execute_network_channel_qualification,
)
from src.ambit.network_channel_runtime import NetworkChannelRuntimeError


def executable(path: Path) -> Path:
    path.write_bytes(b"artifact")
    path.chmod(0o700)
    return path


def configuration(tmp_path: Path) -> NetworkChannelQualificationLinuxConfiguration:
    cgroup = tmp_path / "cgroup"
    cgroup.mkdir()
    return NetworkChannelQualificationLinuxConfiguration(
        "network-channel-qualification-001",
        tmp_path / "evidence",
        "white-lion",
        cgroup,
        executable(tmp_path / "cgroup-probe"),
        executable(tmp_path / "lifecycle-collector"),
        executable(tmp_path / "lifecycle.bpf.o"),
        executable(tmp_path / "connect-collector"),
        executable(tmp_path / "connect.bpf.o"),
        executable(tmp_path / "dns-collector"),
        executable(tmp_path / "dns.bpf.o"),
        executable(tmp_path / "workload"),
        executable(tmp_path / "python"),
        executable(tmp_path / "build-provenance.txt"),
        executable(tmp_path / "runtime-source-SHA256SUMS"),
    )


def test_configuration_accepts_only_present_regular_inputs(tmp_path: Path) -> None:
    value = configuration(tmp_path)

    value.validate()

    value.dns_bpf.unlink()
    value.dns_bpf.symlink_to(value.workload)
    with pytest.raises(NetworkChannelQualificationLinuxError, match="dns_bpf is unsafe"):
        value.validate()


def test_dns_response_is_exact_and_rejects_any_other_query() -> None:
    response = dns_response(_QUERY)

    assert len(_QUERY) == 39
    assert len(response) == 55
    assert response[:2] == _QUERY[:2]
    assert response[2:4] == b"\x81\x80"
    assert response.endswith(b"\x7f\x00\x00\x01")
    with pytest.raises(NetworkChannelQualificationLinuxError, match="unexpected"):
        dns_response(_QUERY[:-1])


def test_failure_schema_is_stable() -> None:
    assert NETWORK_CHANNEL_QUALIFICATION_FAILURE_SCHEMA_V01 == (
        "ambit.network-channel-qualification-failure/v0.1"
    )
    payload = {
        "schema_version": NETWORK_CHANNEL_QUALIFICATION_FAILURE_SCHEMA_V01,
        "run_id": "run",
        "failure_type": "Failure",
        "failure": "detail",
    }
    assert json.loads(json.dumps(payload)) == payload


def test_recursive_bindings_admit_directories_but_reject_symlinks(
    tmp_path: Path,
) -> None:
    nested = tmp_path / "native-capture"
    nested.mkdir()
    artifact = nested / "network.raw"
    artifact.write_bytes(b"record")

    assert _recursive_bindings(tmp_path, set()) == [
        {
            "name": "native-capture/network.raw",
            "sha256": (
                "70ce871f8a3d3fb449bc3c3ace6547cef02dfc74ffe48d912532a724bfdbe5b9"
            ),
            "size_bytes": 6,
        }
    ]

    (tmp_path / "unsafe").symlink_to(artifact)
    with pytest.raises(
        NetworkChannelQualificationLinuxError,
        match="qualification evidence contains an unsafe entry",
    ):
        _recursive_bindings(tmp_path, set())


def test_executor_retains_a_named_failure_record(tmp_path: Path) -> None:
    value = configuration(tmp_path)

    with pytest.raises(NetworkChannelRuntimeError, match="cgroup probe"):
        execute_network_channel_qualification(value)

    partial = Path(f"{value.output_directory}.partial")
    failure = json.loads((partial / "qualification-failure.json").read_bytes())
    assert failure["schema_version"] == NETWORK_CHANNEL_QUALIFICATION_FAILURE_SCHEMA_V01
    assert failure["run_id"] == value.run_id
    assert failure["failure_type"] == "NetworkChannelRuntimeError"
    assert not value.output_directory.exists()
