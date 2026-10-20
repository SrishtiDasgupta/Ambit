from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest

from src.ambit.process_channel_capture_run import materialize_process_channel_capture
from src.ambit.production_apptainer_capture_run import (
    materialize_production_apptainer_capture,
)
from src.ambit.production_runtime_identity_package import (
    ProductionRuntimeIdentityPackageError,
    materialize_production_runtime_identity_package,
    verify_production_runtime_identity_package,
)
from src.ambit.production_workflow_state_source import (
    ProductionWorkflowStateSourceConfiguration,
    begin_production_workflow_state_source,
)
from src.ambit.identifiers import RawEvidenceReference
from src.ambit.schemas.operation_records import InitiatorReference, InitiatorType
from src.ambit.schemas.state_change_records import (
    ProcessState,
    SlurmJobState,
    StateFamily,
    StateSubjectReference,
    StateSubjectType,
    TaskResultState,
    WorkflowStageV02,
)
from src.ambit.schemas.apptainer_invocation import (
    APPTAINER_INVOCATION_OBSERVATION_SCHEMA_V01,
    ApptainerInvocationObservationError,
)
from src.ambit.schemas.process_sensor_records import (
    ExecEvent,
    ProcessEventCommon,
    ProcessEventKind,
    ProcessLifecycleEvent,
    ProcessSensorContext,
    ProcessSensorHealth,
    ProcessSensorScopeMatch,
    ProcessSensorScopeType,
    ProcessSensorStatus,
)
from src.ambit.storage.json_apptainer_invocation import (
    read_apptainer_invocation_observation,
)
from src.ambit.storage.json_pilot_task_process_projection import (
    read_pilot_task_process_projection,
)
from src.ambit.storage.jsonl_process_sensor_records import (
    encode_process_sensor_record,
)

from .test_json_production_workload_barrier import COMMAND, ready
from .test_production_apptainer_capture_run import prepared


ROOT = Path(__file__).resolve().parents[2]


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()


def _process_channel(tmp_path: Path, *, include_pre_attach_roots: bool = False) -> Path:
    subject = ready().subject
    sensor_id = "process-sensor:22222222-2222-4222-8222-222222222222:1"
    context = ProcessSensorContext(
        sensor_instance_id=sensor_id,
        cluster_name=subject.cluster_name,
        node_name=subject.node_name,
        collector_pid=2401,
        collector_euid=0,
        boot_id=subject.boot_id,
        sensor_name="ambit-process-lifecycle-sensor",
        sensor_version="0.1",
        sensor_binary_sha256="a" * 64,
        kernel_release="5.15.0-194-generic",
        btf_sha256="b" * 64,
        scope_type=ProcessSensorScopeType.CGROUP_V2,
        scope_match=ProcessSensorScopeMatch.TARGET_AND_DESCENDANTS,
        ring_buffer_capacity_bytes=1 << 20,
        drain_interval_microseconds=100_000,
        target_cgroup_id=subject.cgroup_id,
        target_cgroup_path=f"/sys/fs/cgroup{subject.cgroup_path}",
        started_at_utc=ready().created_at_utc - timedelta(seconds=1),
        started_boot_ns=1_000,
    )
    started = ProcessSensorHealth(
        sensor_instance_id=sensor_id,
        status=ProcessSensorStatus.STARTED,
        boot_ns=1_000,
        kernel_events_observed=0,
        ring_events_submitted=0,
        ring_reservation_failures=0,
        userspace_events_received=0,
        abi_records_rejected=0,
        events_written=0,
        userspace_write_failures=0,
        error_code=None,
    )
    execution = ProcessLifecycleEvent(
        common=ProcessEventCommon(
            sensor_instance_id=sensor_id,
            sequence=1,
            boot_ns=2_000,
            cpu=1,
            cgroup_id=subject.cgroup_id,
            pid=subject.pid,
            tgid=subject.tgid,
            uid=1001,
            gid=1001,
            comm=b"ambit-gate",
        ),
        event_kind=ProcessEventKind.EXEC,
        event=ExecEvent(
            pid=subject.pid,
            old_pid=subject.pid,
            filename=COMMAND[0].encode(),
            filename_truncated=False,
        ),
    )
    events = [execution]
    if include_pre_attach_roots:
        events = [
            ProcessLifecycleEvent(
                common=replace(
                    execution.common,
                    sequence=1,
                    pid=99,
                    tgid=99,
                    comm=b"controller",
                ),
                event_kind=ProcessEventKind.EXEC,
                event=ExecEvent(
                    pid=99,
                    old_pid=99,
                    filename=b"/opt/ambit/controller",
                    filename_truncated=False,
                ),
            ),
            ProcessLifecycleEvent(
                common=replace(
                    execution.common,
                    sequence=2,
                    pid=701,
                    tgid=701,
                    comm=b"unanchored",
                ),
                event_kind=ProcessEventKind.EXEC,
                event=ExecEvent(
                    pid=701,
                    old_pid=701,
                    filename=b"/opt/ambit/unanchored",
                    filename_truncated=False,
                ),
            ),
            ProcessLifecycleEvent(
                common=replace(
                    execution.common,
                    sequence=3,
                    pid=700,
                    tgid=700,
                    comm=b"apptainer",
                ),
                event_kind=ProcessEventKind.EXEC,
                event=ExecEvent(
                    pid=700,
                    old_pid=700,
                    filename=b"/opt/ambit/apptainer",
                    filename_truncated=False,
                ),
            ),
            replace(execution, common=replace(execution.common, sequence=4)),
        ]
    stopped = ProcessSensorHealth(
        sensor_instance_id=sensor_id,
        status=ProcessSensorStatus.STOPPED,
        boot_ns=2_001,
        kernel_events_observed=len(events),
        ring_events_submitted=len(events),
        ring_reservation_failures=0,
        userspace_events_received=len(events),
        abi_records_rejected=0,
        events_written=len(events),
        userspace_write_failures=0,
        error_code=None,
    )
    stream = b"".join(
        encode_process_sensor_record(item)
        for item in (context, started, *events, stopped)
    )
    native = tmp_path / "process-native"
    native.mkdir()
    payloads = {
        "collector.stderr": b"",
        "process.jsonl": stream,
        "runtime-provenance.json": _canonical(
            {
                "configuration": {
                    "drain_interval_microseconds": 100_000,
                    "ring_capacity_bytes": 1 << 20,
                },
                "inputs": [
                    {
                        "path": "/opt/ambit/process_lifecycle_v01.bpf.o",
                        "role": "bpf-object",
                        "sha256": "b" * 64,
                    },
                    {
                        "path": "/opt/ambit/ambit-process-collector-v01",
                        "role": "collector",
                        "sha256": "a" * 64,
                    },
                ],
                "run_id": ready().run_id,
                "schema_version": "ambit.process-channel-runtime-provenance/v0.1",
                "scope": {
                    "match": "target_and_descendants",
                    "target_cgroup_id": subject.cgroup_id,
                    "target_cgroup_path": f"/sys/fs/cgroup{subject.cgroup_path}",
                },
            }
        ),
    }
    for name, payload in payloads.items():
        (native / name).write_bytes(payload)
    (native / "manifest.json").write_bytes(
        _canonical(
            {
                "files": [
                    {
                        "name": name,
                        "sha256": hashlib.sha256(payload).hexdigest(),
                        "size_bytes": len(payload),
                    }
                    for name, payload in sorted(payloads.items())
                ],
                "run_id": ready().run_id,
                "schema_version": (
                    "ambit.process-channel-native-capture-manifest/v0.1"
                ),
            }
        )
    )
    output = tmp_path / "process-channel"
    materialize_process_channel_capture(native, output)
    return output


def _workflow_source(tmp_path: Path) -> Path:
    subject = ready().subject
    values = iter(range(10, 110, 10))
    recorder = begin_production_workflow_state_source(
        ProductionWorkflowStateSourceConfiguration(
            destination=tmp_path / "workflow-state-source",
            run_id=ready().run_id,
            source_host=subject.node_name,
            boot_id=subject.boot_id,
            controller=InitiatorReference(
                InitiatorType.CONTROLLER,
                f"linux-process-observed:{subject.boot_id}:99:100",
                "production-seven-channel-coordinator-sha256:" + "a" * 64,
            ),
        ),
        monotonic_ns=lambda: next(values),
    )
    running = recorder.observe(
        subject=StateSubjectReference(
            StateSubjectType.SLURM_JOB,
            f"slurm-job-observed:white-lion:{subject.job_id}",
            f"slurm-job:white-lion:{subject.job_id}",
        ),
        state_family=StateFamily.SLURM_JOB,
        previous_state=None,
        new_state=SlurmJobState.RUNNING,
        native_state="RUNNING",
        evidence=(RawEvidenceReference("slurm-live", f"job:{subject.job_id}"),),
    )
    recorder.propose(WorkflowStageV02.SUBMIT_OR_LAUNCH, causes=(running,))
    recorder.propose(WorkflowStageV02.MONITOR, causes=(running,))
    started = recorder.observe(
        subject=StateSubjectReference(
            StateSubjectType.PROCESS,
            subject.process_lifetime_identity,
            "process:qualification-workload",
        ),
        state_family=StateFamily.PROCESS,
        previous_state=None,
        new_state=ProcessState.STARTED,
        native_state="ready",
        evidence=(RawEvidenceReference("workload-ready", "record"),),
    )
    recorder.propose(WorkflowStageV02.EXECUTE, causes=(started,))
    exited = recorder.observe(
        subject=started.subject,
        state_family=StateFamily.PROCESS,
        previous_state=ProcessState.STARTED,
        new_state=ProcessState.EXITED,
        native_state="exit:0",
        evidence=(RawEvidenceReference("workload-execution", "record"),),
    )
    recorder.propose(WorkflowStageV02.COLLECT_AND_VALIDATE, causes=(exited,))
    result = recorder.observe(
        subject=StateSubjectReference(
            StateSubjectType.TASK,
            "task:production-seven-channel-qualification",
            "task:production-seven-channel-qualification:v1",
        ),
        state_family=StateFamily.TASK_RESULT,
        previous_state=None,
        new_state=TaskResultState.VALIDATED_SUCCESS,
        native_state="validated-success",
        evidence=(RawEvidenceReference("qualification-oracle", "result"),),
    )
    recorder.propose(WorkflowStageV02.TERMINAL_SUCCESS, causes=(result,))
    return recorder.seal().directory


def _sources(
    tmp_path: Path, *, include_pre_attach_roots: bool = False
) -> tuple[Path, Path, Path]:
    process = _process_channel(
        tmp_path, include_pre_attach_roots=include_pre_attach_roots
    )
    prepared(tmp_path)
    apptainer = tmp_path / "apptainer-channel"
    materialize_production_apptainer_capture(
        coordination_root=tmp_path,
        compatibility_manifest_path=tmp_path / "compatibility-manifest.json",
        workload_observation_relative_path="terminal/workload-execution.json",
        destination=apptainer,
    )
    return process, apptainer, _workflow_source(tmp_path)


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_same_run_channels_derive_replayable_projection_and_invocation(
    tmp_path: Path,
) -> None:
    process, apptainer, workflow = _sources(tmp_path)
    output = tmp_path / "runtime-identity"

    created = materialize_production_runtime_identity_package(
        process_channel=process,
        apptainer_channel=apptainer,
        workflow_state_source=workflow,
        expected_process_manifest_sha256=_digest(process / "manifest.json"),
        expected_apptainer_manifest_sha256=_digest(apptainer / "manifest.json"),
        expected_workflow_state_manifest_sha256=_digest(workflow / "SHA256SUMS"),
        derivation_path=ROOT / "src/ambit/production_runtime_identity.py",
        destination=output,
    )
    verified = verify_production_runtime_identity_package(
        output,
        derivation_path=ROOT / "src/ambit/production_runtime_identity.py",
    )

    assert verified == created
    projection = read_pilot_task_process_projection(
        output / "task-process-projection.json"
    )
    invocation = read_apptainer_invocation_observation(
        output / "apptainer-invocation.json"
    )
    assert projection.run_id == ready().run_id
    assert len(projection.exec_observations) == 1
    assert projection.exec_observations[0].endpoint_binding_status.value == "confirmed"
    assert invocation.run_id == ready().run_id
    assert invocation.worker_exec_sequence == 1
    assert invocation.worker_process_identity == (
        f"linux-process:{ready().subject.boot_id}:{ready().subject.tgid}:"
        f"start:{ready().subject.process_start_ticks}"
    )
    assert invocation.source_evidence_schema == (
        "ambit.production-apptainer-capture-manifest/v0.1"
    )
    assert invocation.schema_version == (
        "ambit.apptainer-invocation-observation/v0.2"
    )
    with pytest.raises(ApptainerInvocationObservationError):
        replace(
            invocation,
            schema_version=APPTAINER_INVOCATION_OBSERVATION_SCHEMA_V01,
        )


def test_source_substitution_is_rejected_after_resealing_outer_manifest(
    tmp_path: Path,
) -> None:
    process, apptainer, workflow = _sources(tmp_path)
    output = tmp_path / "runtime-identity"
    materialize_production_runtime_identity_package(
        process_channel=process,
        apptainer_channel=apptainer,
        workflow_state_source=workflow,
        expected_process_manifest_sha256=_digest(process / "manifest.json"),
        expected_apptainer_manifest_sha256=_digest(apptainer / "manifest.json"),
        expected_workflow_state_manifest_sha256=_digest(workflow / "SHA256SUMS"),
        derivation_path=ROOT / "src/ambit/production_runtime_identity.py",
        destination=output,
    )
    target = output / "source/process-channel/process.jsonl"
    target.write_bytes(target.read_bytes() + b"x")
    payloads = {
        path.relative_to(output).as_posix(): path.read_bytes()
        for path in output.rglob("*")
        if path.is_file() and path.name != "SHA256SUMS"
    }
    (output / "SHA256SUMS").write_bytes(
        "".join(
            f"{hashlib.sha256(payloads[name]).hexdigest()}  {name}\n"
            for name in sorted(payloads)
        ).encode()
    )

    with pytest.raises(ProductionRuntimeIdentityPackageError):
        verify_production_runtime_identity_package(
            output,
            derivation_path=ROOT / "src/ambit/production_runtime_identity.py",
        )


def test_pre_attach_roots_require_and_receive_exact_lifetime_anchors(
    tmp_path: Path,
) -> None:
    process, apptainer, workflow = _sources(
        tmp_path, include_pre_attach_roots=True
    )
    output = tmp_path / "runtime-identity"

    materialize_production_runtime_identity_package(
        process_channel=process,
        apptainer_channel=apptainer,
        workflow_state_source=workflow,
        expected_process_manifest_sha256=_digest(process / "manifest.json"),
        expected_apptainer_manifest_sha256=_digest(apptainer / "manifest.json"),
        expected_workflow_state_manifest_sha256=_digest(workflow / "SHA256SUMS"),
        derivation_path=ROOT / "src/ambit/production_runtime_identity.py",
        destination=output,
    )

    projection = read_pilot_task_process_projection(
        output / "task-process-projection.json"
    )
    identities = {
        item.tgid: (item.identity_status.value, item.process_vertex_id)
        for item in projection.process_vertices
    }
    boot_id = ready().subject.boot_id
    assert identities[99] == (
        "verified-start",
        f"linux-process:{boot_id}:99:start:100",
    )
    assert identities[700] == (
        "verified-start",
        f"linux-process:{boot_id}:700:start:900",
    )
    assert identities[701] == (
        "birth-not-observed",
        f"observed-process:{boot_id}:701",
    )


def test_workflow_source_substitution_is_rejected_after_outer_reseal(
    tmp_path: Path,
) -> None:
    process, apptainer, workflow = _sources(tmp_path)
    output = tmp_path / "runtime-identity"
    materialize_production_runtime_identity_package(
        process_channel=process,
        apptainer_channel=apptainer,
        workflow_state_source=workflow,
        expected_process_manifest_sha256=_digest(process / "manifest.json"),
        expected_apptainer_manifest_sha256=_digest(apptainer / "manifest.json"),
        expected_workflow_state_manifest_sha256=_digest(workflow / "SHA256SUMS"),
        derivation_path=ROOT / "src/ambit/production_runtime_identity.py",
        destination=output,
    )
    target = output / "source/workflow-state/workflow-state-source.json"
    target.write_bytes(target.read_bytes().replace(b":99:100", b":99:101"))
    payloads = {
        path.relative_to(output).as_posix(): path.read_bytes()
        for path in output.rglob("*")
        if path.is_file() and path.name != "SHA256SUMS"
    }
    (output / "SHA256SUMS").write_bytes(
        "".join(
            f"{hashlib.sha256(payloads[name]).hexdigest()}  {name}\n"
            for name in sorted(payloads)
        ).encode()
    )

    with pytest.raises(ProductionRuntimeIdentityPackageError):
        verify_production_runtime_identity_package(
            output,
            derivation_path=ROOT / "src/ambit/production_runtime_identity.py",
        )
