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
from src.ambit.production_native_apptainer_observation import (
    observe_production_native_apptainer_invocation,
    write_production_native_apptainer_invocation,
)
from src.ambit.production_distributed_seven_channel_runtime import (
    ProductionDistributedEventStreamResults,
)
from src.ambit.schemas.sensor_bundle import SensorChannel
from src.ambit.trusted_executable_authority_runtime import (
    TrustedExecutableAuthorityRuntimeResult,
)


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
        executable_authority=TrustedExecutableAuthorityRuntimeResult(
            tmp_path / "executable-authority",
            RUN,
            (0, 0),
            "4" * 64,
            8,
            8,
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
    assert manifest["schema_version"] == (
        "ambit.production-distributed-node-evidence/v0.5"
    )
    assert manifest["executable_authority_observation"] == {
        "collector_exit_codes": [0, 0],
        "handoff_observations": 8,
        "manifest_sha256": "4" * 64,
        "output_directory": str(tmp_path / "executable-authority"),
        "successful_exec_observations": 8,
    }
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
        "ambit.production-distributed-node-evidence/v0.5"
    )
    assert [item["channel"] for item in manifest["snapshot_observations"]] == [
        "credential-context", "device-accelerator"
    ]


def test_seals_exact_per_rank_apptainer_observations(tmp_path: Path) -> None:
    apptainer = tmp_path / "apptainer"
    image = tmp_path / "lammps.sif"
    apptainer.write_bytes(b"apptainer\n")
    image.write_bytes(b"image\n")
    workload = ("/opt/ambit/lmp", "-in", "/input.lammps")
    workload_sha256 = hashlib.sha256(
        (json.dumps(list(workload), separators=(",", ":")) + "\n").encode()
    ).hexdigest()
    invocations = tmp_path / "invocations"
    invocations.mkdir(mode=0o700)
    for local_task_id in range(2):
        observation = observe_production_native_apptainer_invocation(
            run_id=RUN,
            cluster_name="white-lion",
            job_id=14271,
            step_number=0,
            node_name="white-lion-node3",
            global_task_id=local_task_id,
            local_task_id=local_task_id,
            task_pid=9000 + local_task_id,
            job_argv=(
                str(apptainer), "exec", "--bind", "/input:/input:ro",
                "--pwd", "/work", str(image),
                *workload,
            ),
            expected_apptainer_sha256=hashlib.sha256(
                apptainer.read_bytes()
            ).hexdigest(),
            expected_image_sha256=hashlib.sha256(image.read_bytes()).hexdigest(),
            expected_workload_argv_sha256=workload_sha256,
        )
        write_production_native_apptainer_invocation(
            invocations / f"white-lion-node3.{local_task_id}.json",
            observation,
        )
    original = _sealer(tmp_path)
    sealer = ProductionDistributedNodeSealer(
        **{
            **original.__dict__,
            "snapshot_packages": _snapshot_packages(tmp_path),
            "invocation_directory": invocations,
            "expected_local_task_count": 2,
        }
    )

    result = sealer(_results(tmp_path))
    manifest = json.loads(result.evidence_manifest.read_bytes())

    assert manifest["schema_version"] == (
        "ambit.production-distributed-node-evidence/v0.5"
    )
    assert [
        item["local_task_id"] for item in manifest["invocation_observations"]
    ] == [0, 1]
    assert all(
        item["workload_argv_sha256"] == workload_sha256
        for item in manifest["invocation_observations"]
    )
