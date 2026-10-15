from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.credential_context_capture_run import (
    materialize_credential_context_capture,
)
from src.ambit.credential_context_qualification_binding import (
    credential_context_channel_configuration_v01,
)
from src.ambit.device_accelerator_capture_run import (
    DeviceCommandResult,
    materialize_device_accelerator_capture,
)
from src.ambit.device_accelerator_qualification_binding import (
    device_accelerator_channel_configuration_v01,
)
from src.ambit.production_snapshot_precondition import (
    ProductionSnapshotPreconditionActivation,
    ProductionSnapshotPreconditionError,
    ProductionSnapshotPreconditionVerifier,
)
from src.ambit.production_workload_release_coordinator import (
    ProductionPreconditionVerificationContext,
)
from src.ambit.schemas.credential_context import (
    CredentialClass,
    CredentialExposure,
    CredentialSubjectIdentity,
    derive_process_lifetime_identity,
)
from src.ambit.schemas.credential_context_configuration import (
    CredentialClassificationManifest,
    CredentialEnvironmentRule,
)
from src.ambit.schemas.production_channel_precondition import (
    ProductionChannelPreconditionKind,
)
from src.ambit.schemas.sensor_bundle import SensorChannel
from src.ambit.storage.json_compatibility_manifest import (
    encode_compatibility_manifest,
)
from src.ambit.storage.json_credential_context_configuration import (
    encode_credential_classification_manifest,
)
from src.ambit.storage.json_production_runtime_subject import (
    production_runtime_subject_sha256,
)
from tests.ambit.test_production_workload_release_coordinator import (
    NOW,
    manifest,
    ready,
)


def canonical(value: object) -> bytes:
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode("utf-8")


def implementation(channel: SensorChannel) -> bytes:
    return canonical(
        {
            "schema_version": f"test.{channel.value}-implementation/v0.1",
            "identity": {"identifier": channel.value, "version": "0.1"},
            "components": [{"role": "capture-materializer", "sha256": "a" * 64}],
        }
    )


def context(
    tmp_path: Path,
    channel: SensorChannel,
    configuration_payload: bytes,
    implementation_payload: bytes,
) -> ProductionPreconditionVerificationContext:
    compatibility = manifest()
    compatibility = replace(
        compatibility,
        channels=tuple(
            replace(
                item,
                configuration_sha256=hashlib.sha256(
                    configuration_payload
                ).hexdigest(),
                implementation_sha256=hashlib.sha256(
                    implementation_payload
                ).hexdigest(),
            )
            if item.channel is channel
            else item
            for item in compatibility.channels
        ),
    )
    return ProductionPreconditionVerificationContext(
        coordination_root=tmp_path,
        ready=ready(),
        subject_sha256=production_runtime_subject_sha256(ready().subject),
        compatibility_manifest=compatibility,
        compatibility_manifest_sha256=hashlib.sha256(
            encode_compatibility_manifest(compatibility)
        ).hexdigest(),
    )


def credential_subject(*, cgroup_id: int | None = None) -> CredentialSubjectIdentity:
    subject = ready().subject
    selected_cgroup_id = subject.cgroup_id if cgroup_id is None else cgroup_id
    return CredentialSubjectIdentity(
        boot_id=subject.boot_id,
        tgid=subject.tgid,
        process_start_ticks=subject.process_start_ticks,
        cgroup_id=selected_cgroup_id,
        process_lifetime_identity=derive_process_lifetime_identity(
            boot_id=subject.boot_id,
            tgid=subject.tgid,
            process_start_ticks=subject.process_start_ticks,
        ),
    )


def classification() -> CredentialClassificationManifest:
    return CredentialClassificationManifest(
        rules=(
            CredentialEnvironmentRule(
                carrier_label="synthetic-service-token",
                environment_name="AMBIT_SYNTHETIC_TOKEN",
                credential_class=CredentialClass.SERVICE_TOKEN,
                exposure=CredentialExposure.INHERITED,
            ),
        )
    )


def credential_proc(tmp_path: Path) -> Path:
    subject = ready().subject
    task = tmp_path / "proc" / str(subject.tgid)
    task.mkdir(parents=True)
    suffix = ["S"] + ["0"] * 18 + [str(subject.process_start_ticks)] + ["0"] * 5
    task.joinpath("stat").write_text(
        f"{subject.tgid} (worker) {' '.join(suffix)}\n",
        encoding="ascii",
    )
    task.joinpath("environ").write_bytes(b"AMBIT_SYNTHETIC_TOKEN=secret\0")
    return tmp_path / "proc"


def write_controls(
    tmp_path: Path,
    channel: SensorChannel,
    configuration_payload: bytes,
) -> bytes:
    root = tmp_path / "controls" / channel.value
    root.mkdir(parents=True)
    root.joinpath("configuration.json").write_bytes(configuration_payload)
    implementation_payload = implementation(channel)
    root.joinpath("implementation.json").write_bytes(implementation_payload)
    return implementation_payload


def activation(channel: SensorChannel) -> ProductionSnapshotPreconditionActivation:
    return ProductionSnapshotPreconditionActivation(
        channel=channel,
        capture_relative_path=f"captures/{channel.value}",
        configuration_relative_path=f"controls/{channel.value}/configuration.json",
        implementation_manifest_relative_path=(
            f"controls/{channel.value}/implementation.json"
        ),
    )


def test_credential_snapshot_is_bound_to_exact_live_subject(tmp_path: Path) -> None:
    classification_path = tmp_path / "classification.json"
    classification_payload = encode_credential_classification_manifest(
        classification()
    )
    classification_path.write_bytes(classification_payload)
    capture = tmp_path / "captures" / SensorChannel.CREDENTIAL_CONTEXT.value
    capture.parent.mkdir(parents=True)
    materialize_credential_context_capture(
        run_id=ready().run_id,
        cluster_name=ready().subject.cluster_name,
        node_name=ready().subject.node_name,
        snapshot_sequence=1,
        subject=credential_subject(),
        classification_manifest_path=classification_path,
        destination=capture,
        proc_root=credential_proc(tmp_path),
        utc_clock=lambda: NOW,
        monotonic_ns=lambda: 123,
    )
    configuration_payload = credential_context_channel_configuration_v01(
        hashlib.sha256(classification_payload).hexdigest()
    )
    implementation_payload = write_controls(
        tmp_path,
        SensorChannel.CREDENTIAL_CONTEXT,
        configuration_payload,
    )
    verifier = ProductionSnapshotPreconditionVerifier(
        activation=activation(SensorChannel.CREDENTIAL_CONTEXT),
        implementation_sha256="f" * 64,
        clock=lambda: NOW,
    )

    receipt = verifier.verify(
        context(
            tmp_path,
            SensorChannel.CREDENTIAL_CONTEXT,
            configuration_payload,
            implementation_payload,
        )
    )

    assert receipt.kind is ProductionChannelPreconditionKind.SNAPSHOT_OBSERVED
    assert len(receipt.artifacts) == 7


def device_source(*, gpu: bool = False) -> bytes:
    subject = ready().subject
    return canonical(
        {
            "meta": {
                "plugin": {"data_parser": "data_parser/v0.0.43"},
                "slurm": {"release": "25.05.3", "cluster": subject.cluster_name},
            },
            "jobs": [
                {
                    "cluster": subject.cluster_name,
                    "job_id": subject.job_id,
                    "job_state": ["RUNNING"],
                    "batch_host": subject.node_name,
                    "nodes": subject.node_name,
                    "tres_alloc_str": "cpu=1,mem=1024M"
                    + (",gres/gpu=1" if gpu else ""),
                    "tres_per_node": "gres/gpu:a100=1" if gpu else "",
                    "gres_detail": ["gpu:a100:IDX:0"] if gpu else [],
                }
            ],
            "errors": [],
            "warnings": [],
        }
    )


def test_device_applicability_binds_empty_stderr_and_exact_job(tmp_path: Path) -> None:
    subject = ready().subject
    scontrol = tmp_path / "scontrol"
    scontrol.write_bytes(b"trusted-scontrol\n")
    capture = tmp_path / "captures" / SensorChannel.DEVICE_ACCELERATOR.value
    capture.parent.mkdir(parents=True)
    materialize_device_accelerator_capture(
        run_id=ready().run_id,
        cluster_name=subject.cluster_name,
        node_name=subject.node_name,
        job_id=subject.job_id,
        destination=capture,
        scontrol_path=scontrol,
        scontrol_sha256=hashlib.sha256(scontrol.read_bytes()).hexdigest(),
        command_runner=lambda argv, timeout: DeviceCommandResult(
            0, device_source(), b""
        ),
        subject_observer=credential_subject,
        cgroup_path_observer=lambda job_id, cgroup_id: subject.cgroup_path,
        device_observer=lambda: (),
        utc_clock=lambda: NOW,
        monotonic_ns=lambda: 123,
    )
    configuration_payload = device_accelerator_channel_configuration_v01()
    implementation_payload = write_controls(
        tmp_path,
        SensorChannel.DEVICE_ACCELERATOR,
        configuration_payload,
    )
    verifier = ProductionSnapshotPreconditionVerifier(
        activation=activation(SensorChannel.DEVICE_ACCELERATOR),
        implementation_sha256="e" * 64,
        clock=lambda: NOW,
    )

    receipt = verifier.verify(
        context(
            tmp_path,
            SensorChannel.DEVICE_ACCELERATOR,
            configuration_payload,
            implementation_payload,
        )
    )

    assert receipt.kind is ProductionChannelPreconditionKind.APPLICABILITY_OBSERVED
    stderr = next(
        item for item in receipt.artifacts if item.relative_path.endswith("slurm-job.stderr")
    )
    assert stderr.size_bytes == 0
    assert len(receipt.artifacts) == 9


def test_credential_snapshot_rejects_subject_substitution(tmp_path: Path) -> None:
    classification_path = tmp_path / "classification.json"
    classification_payload = encode_credential_classification_manifest(
        classification()
    )
    classification_path.write_bytes(classification_payload)
    capture = tmp_path / "captures" / SensorChannel.CREDENTIAL_CONTEXT.value
    capture.parent.mkdir(parents=True)
    materialize_credential_context_capture(
        run_id=ready().run_id,
        cluster_name=ready().subject.cluster_name,
        node_name=ready().subject.node_name,
        snapshot_sequence=1,
        subject=credential_subject(cgroup_id=ready().subject.cgroup_id + 1),
        classification_manifest_path=classification_path,
        destination=capture,
        proc_root=credential_proc(tmp_path),
        utc_clock=lambda: NOW,
        monotonic_ns=lambda: 123,
    )
    configuration_payload = credential_context_channel_configuration_v01(
        hashlib.sha256(classification_payload).hexdigest()
    )
    implementation_payload = write_controls(
        tmp_path,
        SensorChannel.CREDENTIAL_CONTEXT,
        configuration_payload,
    )
    verifier = ProductionSnapshotPreconditionVerifier(
        activation=activation(SensorChannel.CREDENTIAL_CONTEXT),
        implementation_sha256="f" * 64,
        clock=lambda: NOW,
    )

    with pytest.raises(
        ProductionSnapshotPreconditionError,
        match="credential snapshot subject disagrees",
    ):
        verifier.verify(
            context(
                tmp_path,
                SensorChannel.CREDENTIAL_CONTEXT,
                configuration_payload,
                implementation_payload,
            )
        )


def test_device_snapshot_rejects_inconsistent_allocation_visibility(
    tmp_path: Path,
) -> None:
    subject = ready().subject
    scontrol = tmp_path / "scontrol"
    scontrol.write_bytes(b"trusted-scontrol\n")
    capture = tmp_path / "captures" / SensorChannel.DEVICE_ACCELERATOR.value
    capture.parent.mkdir(parents=True)
    materialize_device_accelerator_capture(
        run_id=ready().run_id,
        cluster_name=subject.cluster_name,
        node_name=subject.node_name,
        job_id=subject.job_id,
        destination=capture,
        scontrol_path=scontrol,
        scontrol_sha256=hashlib.sha256(scontrol.read_bytes()).hexdigest(),
        command_runner=lambda argv, timeout: DeviceCommandResult(
            0, device_source(gpu=True), b""
        ),
        subject_observer=credential_subject,
        cgroup_path_observer=lambda job_id, cgroup_id: subject.cgroup_path,
        device_observer=lambda: (),
        utc_clock=lambda: NOW,
        monotonic_ns=lambda: 123,
    )
    configuration_payload = device_accelerator_channel_configuration_v01()
    implementation_payload = write_controls(
        tmp_path,
        SensorChannel.DEVICE_ACCELERATOR,
        configuration_payload,
    )
    verifier = ProductionSnapshotPreconditionVerifier(
        activation=activation(SensorChannel.DEVICE_ACCELERATOR),
        implementation_sha256="e" * 64,
        clock=lambda: NOW,
    )

    with pytest.raises(
        ProductionSnapshotPreconditionError,
        match="device applicability subject or result disagrees",
    ):
        verifier.verify(
            context(
                tmp_path,
                SensorChannel.DEVICE_ACCELERATOR,
                configuration_payload,
                implementation_payload,
            )
        )
