from pathlib import Path

import pytest

from src.ambit.filesystem_channel_runtime import (
    FilesystemChannelCollectorLaunchRequest,
    FilesystemChannelRuntimeError,
)
from src.ambit.filesystem_channel_runtime_linux import collector_command


def _request(tmp_path: Path) -> FilesystemChannelCollectorLaunchRequest:
    return FilesystemChannelCollectorLaunchRequest(
        executable=tmp_path / "collector",
        bpf_object=tmp_path / "filesystem.bpf.o",
        target_cgroup=tmp_path / "cgroup",
        target_cgroup_id=42,
        ring_capacity_bytes=262_144,
        drain_interval_microseconds=1_000,
        raw_output=tmp_path / "capture" / "filesystem.raw",
        terminal_output=tmp_path / "capture" / "collector-terminal.json",
        stderr_output=tmp_path / "capture" / "collector.stderr",
    )


def test_collector_command_is_shell_free_and_uses_descendant_scope(
    tmp_path: Path,
) -> None:
    request = _request(tmp_path)

    assert collector_command(request, 9) == (
        str(request.executable),
        str(request.bpf_object),
        str(request.target_cgroup),
        "42",
        "target-and-descendants",
        "262144",
        "1000",
        str(request.raw_output),
        str(request.terminal_output),
        "9",
    )


def test_collector_command_rejects_invalid_readiness_descriptor(tmp_path: Path) -> None:
    with pytest.raises(FilesystemChannelRuntimeError, match="readiness"):
        collector_command(_request(tmp_path), 2)
