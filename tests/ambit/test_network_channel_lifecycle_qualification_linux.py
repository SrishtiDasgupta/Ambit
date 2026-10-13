from __future__ import annotations

from pathlib import Path

import pytest

from src.ambit.network_channel_lifecycle_qualification import (
    NetworkChannelLifecycleScenario,
)
from src.ambit.network_channel_lifecycle_qualification_linux import (
    NetworkChannelLifecycleQualificationLinuxConfiguration,
    NetworkChannelLifecycleQualificationLinuxError,
)


def artifact(path: Path, executable: bool = False) -> Path:
    path.write_bytes(b"artifact")
    path.chmod(0o700 if executable else 0o400)
    return path


def configuration(tmp_path: Path) -> NetworkChannelLifecycleQualificationLinuxConfiguration:
    cgroup = tmp_path / "cgroup"
    cgroup.mkdir()
    return NetworkChannelLifecycleQualificationLinuxConfiguration(
        "network-lifecycle-failure-001",
        tmp_path / "evidence",
        NetworkChannelLifecycleScenario.READINESS_EXIT,
        "white-lion",
        cgroup,
        artifact(tmp_path / "probe", True),
        artifact(tmp_path / "fixture", True),
        artifact(tmp_path / "lifecycle.bpf.o"),
        artifact(tmp_path / "connect", True),
        artifact(tmp_path / "connect.bpf.o"),
        artifact(tmp_path / "dns", True),
        artifact(tmp_path / "dns.bpf.o"),
        artifact(tmp_path / "subject", True),
        artifact(tmp_path / "python", True),
        artifact(tmp_path / "build-provenance.txt"),
        artifact(tmp_path / "runtime-source-SHA256SUMS"),
    )


def test_failure_cell_configuration_requires_frozen_regular_inputs(tmp_path: Path) -> None:
    value = configuration(tmp_path)

    value.validate()

    value.dns_bpf.unlink()
    value.dns_bpf.symlink_to(value.connect_bpf)
    with pytest.raises(NetworkChannelLifecycleQualificationLinuxError, match="dns_bpf is unsafe"):
        value.validate()
