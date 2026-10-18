from __future__ import annotations

import hashlib
from datetime import timedelta
from pathlib import Path

import pytest

from src.ambit.production_slurm_terminal_handoff import (
    ProductionSlurmTerminalHandoffError,
    materialize_production_slurm_terminal_handoff,
    verify_production_slurm_terminal_handoff,
)
from src.ambit.schemas.production_workload_barrier import (
    ProductionChannelPrecondition,
    ProductionWorkloadRelease,
)
from src.ambit.schemas.production_workload_execution import (
    ProductionWorkloadExecutionObservation,
    ProductionWorkloadTermination,
)
from src.ambit.schemas.sensor_bundle import SensorChannel
from src.ambit.storage.json_compatibility_manifest import (
    encode_compatibility_manifest,
)
from src.ambit.storage.json_production_channel_precondition import (
    production_channel_precondition_receipt_sha256,
    write_production_channel_precondition_receipt,
)
from src.ambit.storage.json_production_slurm_terminal import (
    read_production_slurm_terminal_handoff,
)
from src.ambit.storage.json_production_workload_barrier import (
    encode_production_workload_release,
    write_production_workload_ready,
    write_production_workload_release,
)
from src.ambit.storage.json_production_workload_execution import (
    write_production_workload_execution_observation,
)

from .test_json_production_workload_barrier import preconditions
from .test_production_slurm_precondition import arrange
from .test_production_workload_release_coordinator import COMMAND


def prepared(tmp_path: Path):
    verifier, context = arrange(tmp_path)
    receipt = verifier.verify(context)
    receipts = tmp_path / "preconditions"
    receipts.mkdir(mode=0o700)
    write_production_channel_precondition_receipt(receipts / "slurm.json", receipt)
    write_production_workload_ready(tmp_path / "workload-ready.json", context.ready)
    channel_preconditions = tuple(
        ProductionChannelPrecondition(
            channel=item.channel,
            evidence_sha256=(
                production_channel_precondition_receipt_sha256(receipt)
                if item.channel is SensorChannel.SLURM
                else item.evidence_sha256
            ),
        )
        for item in preconditions()
    )
    release = ProductionWorkloadRelease(
        run_id=context.ready.run_id,
        nonce=context.ready.nonce,
        created_at_utc=context.ready.created_at_utc + timedelta(seconds=1),
        subject_sha256=context.subject_sha256,
        compatibility_epoch_id=context.compatibility_manifest.compatibility_epoch_id,
        compatibility_manifest_sha256=context.compatibility_manifest_sha256,
        sif_sha256=context.ready.sif_sha256,
        command_argv=COMMAND,
        command_argv_sha256=context.ready.command_argv_sha256,
        channel_preconditions=channel_preconditions,
    )
    write_production_workload_release(tmp_path / "workload-release.json", release)
    compatibility = tmp_path / "compatibility-manifest.json"
    compatibility.write_bytes(
        encode_compatibility_manifest(context.compatibility_manifest)
    )
    workload = ProductionWorkloadExecutionObservation(
        run_id=release.run_id,
        workload_release_sha256=hashlib.sha256(
            encode_production_workload_release(release)
        ).hexdigest(),
        observed_at_utc=release.created_at_utc + timedelta(seconds=1),
        termination=ProductionWorkloadTermination.EXITED,
        exit_code=17,
        reason_code=None,
    )
    terminal = tmp_path / "terminal"
    terminal.mkdir(mode=0o700)
    write_production_workload_execution_observation(
        terminal / "workload-execution.json", workload
    )
    return context, receipt, release, workload, compatibility


def test_materializes_exact_external_slurm_terminal_handoff(tmp_path: Path) -> None:
    context, receipt, release, workload, compatibility = prepared(tmp_path)
    destination = tmp_path / "terminal" / "slurm-terminal-handoff.json"

    created = materialize_production_slurm_terminal_handoff(
        coordination_root=tmp_path,
        compatibility_manifest_path=compatibility,
        workload_observation_relative_path="terminal/workload-execution.json",
        destination=destination,
        clock=lambda: workload.observed_at_utc + timedelta(seconds=1),
    )

    assert read_production_slurm_terminal_handoff(destination) == created
    assert created.run_id == release.run_id
    assert created.job_id == context.ready.subject.job_id
    assert created.step_id == context.ready.subject.step_id
    assert created.slurm_precondition_sha256 == hashlib.sha256(
        (tmp_path / "preconditions" / "slurm.json").read_bytes()
    ).hexdigest()
    assert receipt.channel is SensorChannel.SLURM


def test_handoff_rejects_changed_live_slurm_artifact(tmp_path: Path) -> None:
    _, receipt, _, workload, compatibility = prepared(tmp_path)
    target = tmp_path / receipt.artifacts[0].relative_path
    target.write_bytes(target.read_bytes() + b"substitution")

    with pytest.raises(
        ProductionSlurmTerminalHandoffError,
        match="artifact disagrees",
    ):
        materialize_production_slurm_terminal_handoff(
            coordination_root=tmp_path,
            compatibility_manifest_path=compatibility,
            workload_observation_relative_path="terminal/workload-execution.json",
            destination=tmp_path / "terminal" / "slurm-terminal-handoff.json",
            clock=lambda: workload.observed_at_utc + timedelta(seconds=1),
        )


def test_handoff_rejects_early_observer_time(tmp_path: Path) -> None:
    _, _, release, _, compatibility = prepared(tmp_path)

    with pytest.raises(ProductionSlurmTerminalHandoffError, match="time"):
        materialize_production_slurm_terminal_handoff(
            coordination_root=tmp_path,
            compatibility_manifest_path=compatibility,
            workload_observation_relative_path="terminal/workload-execution.json",
            destination=tmp_path / "terminal" / "slurm-terminal-handoff.json",
            clock=lambda: release.created_at_utc,
        )


def test_independently_verifies_exact_handoff_without_writing(tmp_path: Path) -> None:
    _, _, _, workload, compatibility = prepared(tmp_path)
    destination = tmp_path / "terminal" / "slurm-terminal-handoff.json"
    created = materialize_production_slurm_terminal_handoff(
        coordination_root=tmp_path,
        compatibility_manifest_path=compatibility,
        workload_observation_relative_path="terminal/workload-execution.json",
        destination=destination,
        clock=lambda: workload.observed_at_utc + timedelta(seconds=1),
    )
    before = destination.stat()
    before_immutable_metadata = (
        before.st_mode,
        before.st_ino,
        before.st_dev,
        before.st_nlink,
        before.st_uid,
        before.st_gid,
        before.st_size,
        before.st_mtime_ns,
        before.st_ctime_ns,
    )

    verified = verify_production_slurm_terminal_handoff(
        coordination_root=tmp_path,
        compatibility_manifest_path=compatibility,
        workload_observation_relative_path="terminal/workload-execution.json",
        handoff_path=destination,
    )

    assert verified == created
    after = destination.stat()
    # Reading an otherwise immutable handoff can update atime on some CI
    # filesystems.  Verification must not alter content or publication
    # metadata, but atime is not evidence of a write.
    assert (
        after.st_mode,
        after.st_ino,
        after.st_dev,
        after.st_nlink,
        after.st_uid,
        after.st_gid,
        after.st_size,
        after.st_mtime_ns,
        after.st_ctime_ns,
    ) == before_immutable_metadata


def test_verifier_rejects_source_substitution_after_publication(
    tmp_path: Path,
) -> None:
    _, receipt, _, workload, compatibility = prepared(tmp_path)
    destination = tmp_path / "terminal" / "slurm-terminal-handoff.json"
    materialize_production_slurm_terminal_handoff(
        coordination_root=tmp_path,
        compatibility_manifest_path=compatibility,
        workload_observation_relative_path="terminal/workload-execution.json",
        destination=destination,
        clock=lambda: workload.observed_at_utc + timedelta(seconds=1),
    )
    artifact = tmp_path / receipt.artifacts[0].relative_path
    artifact.write_bytes(artifact.read_bytes() + b"substitution")

    with pytest.raises(ProductionSlurmTerminalHandoffError):
        verify_production_slurm_terminal_handoff(
            coordination_root=tmp_path,
            compatibility_manifest_path=compatibility,
            workload_observation_relative_path="terminal/workload-execution.json",
            handoff_path=destination,
        )


def test_verifier_rejects_handoff_substitution(tmp_path: Path) -> None:
    _, _, _, workload, compatibility = prepared(tmp_path)
    destination = tmp_path / "terminal" / "slurm-terminal-handoff.json"
    created = materialize_production_slurm_terminal_handoff(
        coordination_root=tmp_path,
        compatibility_manifest_path=compatibility,
        workload_observation_relative_path="terminal/workload-execution.json",
        destination=destination,
        clock=lambda: workload.observed_at_utc + timedelta(seconds=1),
    )
    payload = destination.read_bytes()
    destination.write_bytes(
        payload.replace(
            created.workload_execution_sha256.encode("ascii"),
            b"0" * 64,
        )
    )

    with pytest.raises(
        ProductionSlurmTerminalHandoffError,
        match="disagrees with its source chain",
    ):
        verify_production_slurm_terminal_handoff(
            coordination_root=tmp_path,
            compatibility_manifest_path=compatibility,
            workload_observation_relative_path="terminal/workload-execution.json",
            handoff_path=destination,
        )


def test_verifier_rejects_symlinked_handoff(tmp_path: Path) -> None:
    _, _, _, workload, compatibility = prepared(tmp_path)
    destination = tmp_path / "terminal" / "slurm-terminal-handoff.json"
    actual = tmp_path / "terminal" / "actual-handoff.json"
    materialize_production_slurm_terminal_handoff(
        coordination_root=tmp_path,
        compatibility_manifest_path=compatibility,
        workload_observation_relative_path="terminal/workload-execution.json",
        destination=actual,
        clock=lambda: workload.observed_at_utc + timedelta(seconds=1),
    )
    destination.symlink_to(actual)

    with pytest.raises(
        ProductionSlurmTerminalHandoffError,
        match="unavailable or invalid",
    ):
        verify_production_slurm_terminal_handoff(
            coordination_root=tmp_path,
            compatibility_manifest_path=compatibility,
            workload_observation_relative_path="terminal/workload-execution.json",
            handoff_path=destination,
        )
