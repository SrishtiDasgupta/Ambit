from __future__ import annotations

import json
import hashlib
import os
from pathlib import Path

import pytest

from src.ambit.filesystem_channel_runtime import FilesystemChannelRuntimeResult
from src.ambit.network_channel_runtime import NetworkChannelRuntimeResult
from src.ambit.process_channel_runtime import ProcessChannelRuntimeResult
from src.ambit.production_distributed_node_sealer import (
    ProductionDistributedNodeSealer,
    ProductionDistributedNodeSealerError,
)
from src.ambit.production_distributed_seven_channel_runtime import (
    ProductionDistributedEventStreamResults,
)
from src.ambit.schemas.sensor_bundle import SensorChannel


RUN = "distributed-node-seal-001"


def _preconditions(tmp_path: Path):
    values = []
    for channel in SensorChannel:
        path = tmp_path / f"{channel.value}.json"
        path.write_bytes((channel.value + "\n").encode("ascii"))
        values.append((channel, path))
    return tuple(values)


def _results(tmp_path: Path, *, network: bool = True):
    return ProductionDistributedEventStreamResults(
        process=ProcessChannelRuntimeResult(
            tmp_path / "process", RUN, 0, "1" * 64
        ),
        filesystem=FilesystemChannelRuntimeResult(
            tmp_path / "filesystem", RUN, 0, "2" * 64
        ),
        network=(
            NetworkChannelRuntimeResult(
                tmp_path / "network", RUN, (0, 0, 0), "3" * 64
            )
            if network
            else None
        ),
        failure_codes=(() if network else ("network-collector-finalization-failed",)),
    )


def _sealer(tmp_path: Path) -> ProductionDistributedNodeSealer:
    destination = tmp_path / "terminal"
    destination.mkdir(mode=0o700)
    return ProductionDistributedNodeSealer(
        run_id=RUN,
        job_id=14271,
        node_name="white-lion-node3",
        destination=destination,
        channel_preconditions=_preconditions(tmp_path),
        trusted_uid=os.getuid(),
    )


def _snapshot_packages(tmp_path: Path):
    values = []
    for channel in (
        SensorChannel.CREDENTIAL_CONTEXT,
        SensorChannel.DEVICE_ACCELERATOR,
    ):
        root = tmp_path / f"snapshot-{channel.value}"
        root.mkdir()
        payload = (channel.value + "\n").encode()
        (root / "outcome.json").write_bytes(payload)
        (root / "SHA256SUMS").write_text(
            f"{hashlib.sha256(payload).hexdigest()}  outcome.json\n",
            encoding="ascii",
        )
        values.append((channel, root))
    return tuple(values)


def test_seals_all_node_inputs_and_stream_results_write_once(
    tmp_path: Path,
) -> None:
    sealer = _sealer(tmp_path)
    result = sealer(_results(tmp_path))
    manifest = json.loads(result.evidence_manifest.read_bytes())
    outcome = json.loads(result.sensor_bundle_outcome.read_bytes())

    assert result.qualified is True
    assert result.failure_codes == ()
    assert [item["channel"] for item in manifest["channel_preconditions"]] == [
        channel.value for channel in SensorChannel
    ]
    assert [item["channel"] for item in manifest["event_streams"]] == [
        "process-lifecycle", "filesystem", "network-service"
    ]
    assert outcome["qualified"] is True
    with pytest.raises(
        ProductionDistributedNodeSealerError,
        match="already exists",
    ):
        sealer(_results(tmp_path))


def test_missing_stream_remains_explicitly_unqualified(tmp_path: Path) -> None:
    result = _sealer(tmp_path)(_results(tmp_path, network=False))
    assert result.qualified is False
    assert result.failure_codes == (
        "network-collector-finalization-failed",
        "network-service-runtime-missing",
    )


def test_seals_live_snapshot_package_bindings(tmp_path: Path) -> None:
    original = _sealer(tmp_path)
    sealer = ProductionDistributedNodeSealer(
        **{
            **original.__dict__,
            "snapshot_packages": _snapshot_packages(tmp_path),
        }
    )

    result = sealer(_results(tmp_path))
    manifest = json.loads(result.evidence_manifest.read_bytes())

    assert manifest["schema_version"] == (
        "ambit.production-distributed-node-evidence/v0.3"
    )
    assert [item["channel"] for item in manifest["snapshot_observations"]] == [
        "credential-context", "device-accelerator"
    ]
