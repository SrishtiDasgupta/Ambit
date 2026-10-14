from __future__ import annotations

from pathlib import Path

import pytest

from src.ambit.process_channel_runtime import (
    ProcessChannelCollectorLaunchRequest,
    ProcessChannelRuntimeError,
)
from src.ambit.process_channel_runtime_linux import collector_command


def _request(tmp_path: Path) -> ProcessChannelCollectorLaunchRequest:
    return ProcessChannelCollectorLaunchRequest(
        executable=tmp_path / "collector",
        bpf_object=tmp_path / "process.bpf.o",
        cluster_name="white-lion",
        target_cgroup=tmp_path / "cgroup",
        target_cgroup_id=42,
        ring_capacity_bytes=262_144,
        drain_interval_microseconds=100_000,
        partial_output=tmp_path / "capture" / "process.jsonl.partial",
        final_output=tmp_path / "capture" / "process.jsonl",
        stderr_output=tmp_path / "capture" / "collector.stderr",
    )


def test_collector_command_is_direct_and_uses_frozen_scope(tmp_path: Path) -> None:
    request = _request(tmp_path)

    assert collector_command(request, 9) == (
        str(request.executable),
        "--bpf-object",
        str(request.bpf_object),
        "--cluster",
        "white-lion",
        "--target-cgroup",
        str(request.target_cgroup),
        "--scope",
        "descendants",
        "--ring-capacity-bytes",
        "262144",
        "--drain-interval-us",
        "100000",
        "--ready-fd",
        "9",
        "--output-directory",
        str(request.final_output.parent),
        "--partial-name",
        "process.jsonl.partial",
        "--final-name",
        "process.jsonl",
    )


def test_collector_command_rejects_invalid_descriptor_or_output_layout(
    tmp_path: Path,
) -> None:
    request = _request(tmp_path)

    with pytest.raises(ProcessChannelRuntimeError, match="readiness"):
        collector_command(request, 2)
    with pytest.raises(ProcessChannelRuntimeError, match="output"):
        collector_command(
            ProcessChannelCollectorLaunchRequest(
                **{**request.__dict__, "partial_output": tmp_path / "elsewhere.partial"}
            ),
            9,
        )
