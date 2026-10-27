from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.production_distributed_capture_linux import (
    ProductionDistributedCaptureLinuxError,
)
from src.ambit.production_distributed_node_helper_linux import (
    ProductionDistributedNodeFinalization,
    ProductionDistributedNodeHelperLinuxError,
    activate_production_distributed_node_capture,
    finalize_production_distributed_node_capture,
)
from src.ambit.schemas.production_distributed_capture import (
    ProductionChannelCaptureScope,
    ProductionDistributedCapturePlan,
    ProductionDistributedChannelScope,
    ProductionNodeCaptureFailure,
    ProductionNodeCaptureReady,
    ProductionNodeCaptureTerminal,
)
from src.ambit.schemas.sensor_bundle import SensorChannel
from src.ambit.storage.json_production_distributed_capture import (
    decode_production_distributed_capture_record,
)


NOW = datetime(2026, 10, 27, 15, 0, tzinfo=timezone.utc)


def _plan() -> ProductionDistributedCapturePlan:
    scopes = (
        ProductionChannelCaptureScope.TARGET_AND_DESCENDANTS,
        ProductionChannelCaptureScope.TARGET_AND_DESCENDANTS,
        ProductionChannelCaptureScope.EXACT_CGROUP,
        ProductionChannelCaptureScope.NODE_SNAPSHOT,
        ProductionChannelCaptureScope.ALLOCATION,
        ProductionChannelCaptureScope.INVOCATION,
        ProductionChannelCaptureScope.RESOURCE_CONDITIONAL,
    )
    return ProductionDistributedCapturePlan(
        run_id="distributed-node-helper-001",
        nonce="a" * 64,
        cluster_name="white-lion",
        job_id=14231,
        expected_nodes=("white-lion-node3",),
        release_sha256="b" * 64,
        compatibility_manifest_sha256="c" * 64,
        sensor_bundle_plan_sha256="d" * 64,
        channel_scopes=tuple(
            ProductionDistributedChannelScope(channel, scope)
            for channel, scope in zip(SensorChannel, scopes)
        ),
        created_at_utc=NOW,
    )


class _Runtime:
    def __init__(
        self,
        preconditions: tuple[tuple[SensorChannel, Path], ...],
        finalization: ProductionDistributedNodeFinalization | Exception,
    ) -> None:
        self.channel_preconditions = preconditions
        self.finalization = finalization
        self.abort_reasons: list[str] = []

    def abort(self, reason: str) -> None:
        self.abort_reasons.append(reason)

    def finalize(self) -> ProductionDistributedNodeFinalization:
        if isinstance(self.finalization, Exception):
            raise self.finalization
        return self.finalization


def _inputs(tmp_path: Path) -> tuple[Path, Path, tuple[tuple[SensorChannel, Path], ...]]:
    tmp_path.mkdir(parents=True, exist_ok=True)
    boot = tmp_path / "boot_id"
    boot.write_text("11111111-1111-4111-8111-111111111111\n", encoding="ascii")
    implementation = tmp_path / "helper.pyz"
    implementation.write_bytes(b"distributed node helper")
    cgroup = tmp_path / "sys/fs/cgroup/slurm/job_14231"
    cgroup.mkdir(parents=True)
    preconditions = []
    for channel in SensorChannel:
        path = tmp_path / f"{channel.value}.json"
        path.write_bytes(channel.value.encode())
        preconditions.append((channel, path))
    return boot, implementation, tuple(preconditions)


def _activate(tmp_path: Path, runtime: _Runtime):
    boot, implementation, _ = _inputs(tmp_path)
    return activate_production_distributed_node_capture(
        plan=_plan(),
        node_name="white-lion-node3",
        scheduler_job_id=14231,
        job_cgroup_path=tmp_path / "sys/fs/cgroup/slurm/job_14231",
        activation_implementation=implementation,
        registration_path=tmp_path / "ready.json",
        failure_path=tmp_path / "failure.json",
        failure_evidence_path=tmp_path / "activation-failure.json",
        activator=lambda: runtime,
        clock=lambda: NOW,
        boot_id_path=boot,
        effective_uid=0,
        observed_host_name="white-lion-node3",
    )


def test_activates_registers_and_finalizes_owned_runtime(tmp_path: Path) -> None:
    _, _, preconditions = _inputs(tmp_path / "initial")
    manifest = tmp_path / "manifest"
    outcome = tmp_path / "outcome"
    manifest.write_bytes(b"manifest\n")
    outcome.write_bytes(b"outcome\n")
    runtime = _Runtime(
        preconditions,
        ProductionDistributedNodeFinalization(manifest, outcome, True, ()),
    )
    live = _activate(tmp_path / "active", runtime)

    ready = decode_production_distributed_capture_record(
        (tmp_path / "active/ready.json").read_bytes()
    )
    assert isinstance(ready, ProductionNodeCaptureReady)
    terminal = finalize_production_distributed_node_capture(
        live=live,
        terminal_path=tmp_path / "terminal.json",
        failure_evidence_path=tmp_path / "terminal-failure.json",
        clock=lambda: NOW,
    )
    assert terminal.qualified is True
    assert terminal.evidence_manifest_sha256 == hashlib.sha256(b"manifest\n").hexdigest()
    assert isinstance(
        decode_production_distributed_capture_record(
            (tmp_path / "terminal.json").read_bytes()
        ),
        ProductionNodeCaptureTerminal,
    )
    assert runtime.abort_reasons == []


def test_readiness_failure_aborts_runtime_and_publishes_failure(tmp_path: Path) -> None:
    _, _, preconditions = _inputs(tmp_path / "initial")
    runtime = _Runtime(preconditions[:-1], RuntimeError("unused"))

    with pytest.raises(
        ProductionDistributedNodeHelperLinuxError,
        match="distributed node activation failed",
    ):
        _activate(tmp_path / "active", runtime)

    assert runtime.abort_reasons == ["distributed-node-activation-failed"]
    failure = decode_production_distributed_capture_record(
        (tmp_path / "active/failure.json").read_bytes()
    )
    assert isinstance(failure, ProductionNodeCaptureFailure)
    assert failure.reason_code == "node-activation-failed"
    assert not (tmp_path / "active/ready.json").exists()


def test_finalization_failure_is_retained_as_unqualified_terminal(tmp_path: Path) -> None:
    _, _, preconditions = _inputs(tmp_path / "initial")
    runtime = _Runtime(preconditions, RuntimeError("collector stop failed"))
    live = _activate(tmp_path / "active", runtime)

    terminal = finalize_production_distributed_node_capture(
        live=live,
        terminal_path=tmp_path / "terminal.json",
        failure_evidence_path=tmp_path / "terminal-failure.json",
        clock=lambda: NOW,
    )
    assert terminal.qualified is False
    assert terminal.failure_codes == ("node-finalization-failed",)
    assert (tmp_path / "terminal-failure.json").is_file()
    assert runtime.abort_reasons == ["distributed-node-finalization-failed"]


def test_preflight_rejects_non_root_before_activation(tmp_path: Path) -> None:
    boot, implementation, preconditions = _inputs(tmp_path)
    runtime = _Runtime(preconditions, RuntimeError("unused"))
    called = False

    def activate() -> _Runtime:
        nonlocal called
        called = True
        return runtime

    with pytest.raises(ProductionDistributedCaptureLinuxError, match="root-owned"):
        activate_production_distributed_node_capture(
            plan=_plan(),
            node_name="white-lion-node3",
            scheduler_job_id=14231,
            job_cgroup_path=tmp_path / "sys/fs/cgroup/slurm/job_14231",
            activation_implementation=implementation,
            registration_path=tmp_path / "ready.json",
            failure_path=tmp_path / "failure.json",
            failure_evidence_path=tmp_path / "activation-failure.json",
            activator=activate,
            clock=lambda: NOW,
            boot_id_path=boot,
            effective_uid=1000,
            observed_host_name="white-lion-node3",
        )
    assert called is False
