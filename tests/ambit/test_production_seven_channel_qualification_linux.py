from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.production_event_stream_runtime_linux import (
    ProductionEventStreamRuntimeConfiguration,
)
from src.ambit.production_event_stream_terminal_linux import (
    ProductionEventStreamTerminalConfiguration,
    ProductionEventStreamTerminalLinuxError,
    ProductionEventStreamTerminalResult,
)
from src.ambit.production_network_qualification_service import (
    ProductionNetworkQualificationServiceResult,
)
from src.ambit.production_workflow_state_source import (
    ProductionWorkflowStateSourceConfiguration,
    verify_production_workflow_state_source,
)
from src.ambit.network_channel_qualification_linux import (
    NETWORK_CHANNEL_QUALIFICATION_DNS_QUERY_V01,
    dns_response,
)
from src.ambit.production_seven_channel_lifecycle_linux import (
    ProductionSevenChannelLiveInputs,
    ProductionSevenChannelReleasedWorkload,
)
from src.ambit.schemas.production_workload_execution import (
    ProductionWorkloadExecutionObservation,
    ProductionWorkloadTermination,
)
from src.ambit.schemas.operation_records import InitiatorReference, InitiatorType
from src.ambit.production_seven_channel_qualification_linux import (
    ProductionSevenChannelQualificationConfiguration,
    ProductionSevenChannelQualificationLinuxError,
    ProductionWorkloadCompletionMode,
    run_production_seven_channel_qualification,
)
from src.ambit.storage.json_production_network_qualification_service import (
    read_production_network_qualification_service_result,
)

from .test_production_event_stream_terminal_linux import terminal_configuration
from .test_production_seven_channel_activation_linux import request, ready


def runtime_configuration(tmp_path: Path) -> ProductionEventStreamRuntimeConfiguration:
    return ProductionEventStreamRuntimeConfiguration(
        run_id=ready().run_id,
        coordination_root=tmp_path,
        cluster_name="white-lion",
        cgroup_root=tmp_path / "cgroup",
        cgroup_probe=tmp_path / "cgroup-probe",
        runtime_identity=Path("/usr/bin/python3"),
        process_collector=tmp_path / "process-collector",
        process_bpf=tmp_path / "process.bpf.o",
        filesystem_collector=tmp_path / "filesystem-collector",
        filesystem_bpf=tmp_path / "filesystem.bpf.o",
        network_lifecycle_collector=tmp_path / "network-lifecycle-collector",
        network_lifecycle_bpf=tmp_path / "network-lifecycle.bpf.o",
        network_connect_collector=tmp_path / "network-connect-collector",
        network_connect_bpf=tmp_path / "network-connect.bpf.o",
        network_dns_collector=tmp_path / "network-dns-collector",
        network_dns_bpf=tmp_path / "network-dns.bpf.o",
        dns_server_port=1,
        process_output_relative_path="runtime/process",
        filesystem_output_relative_path="runtime/filesystem",
        network_output_relative_path="runtime/network",
        readiness_timeout_seconds=10,
        stop_timeout_seconds=10,
    )


def configuration(tmp_path: Path) -> ProductionSevenChannelQualificationConfiguration:
    workload = tmp_path / "ambit-production-qualification-workload-v01"
    workload.write_bytes(b"qualified-workload")
    workload.chmod(0o555)
    configured = request(tmp_path)
    configured = replace(
        configured,
        launch=replace(configured.launch, command_argv=(str(workload),)),
    )
    terminal = replace(
        terminal_configuration(tmp_path),
        coordination_root=tmp_path,
    )
    return ProductionSevenChannelQualificationConfiguration(
        activation_template=configured,
        runtime_template=runtime_configuration(tmp_path),
        terminal=terminal,
        expected_compatibility_manifest_sha256="f" * 64,
        workload_path=workload,
        workload_sha256=hashlib.sha256(b"qualified-workload").hexdigest(),
        workload_truth_relative_path="qualification/network-workload.json",
        service_result_relative_path="qualification/network-service.json",
        service_timeout_seconds=30,
        workflow_state=ProductionWorkflowStateSourceConfiguration(
            destination=tmp_path / "workflow-state-source",
            run_id=ready().run_id,
            source_host="white-lion-node3",
            boot_id="292742ba-1227-4ef5-972e-12856c2032cd",
            controller=InitiatorReference(
                InitiatorType.CONTROLLER,
                "linux-process-observed:292742ba-1227-4ef5-972e-12856c2032cd:1:2",
                "controller:ambit-production-seven-channel-v01",
            ),
        ),
    )


def truth_payload(dns_port: int, tcp_port: int) -> bytes:
    subject = ready().subject
    return (
        json.dumps(
            {
                "schema_version": "ambit.network-channel-qualification-workload/v0.1",
                "cgroup_id": subject.cgroup_id,
                "dns_bytes_received": 55,
                "dns_bytes_sent": 39,
                "dns_port": dns_port,
                "dns_socket_cookie": 1001,
                "network_namespace_inode": 4026531840,
                "pid": subject.pid,
                "tcp_port": tcp_port,
                "tcp_socket_cookie": 1002,
                "tgid": subject.tgid,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode()


class Service:
    bind_address = "127.0.0.1"
    dns_server_port = 53001
    tcp_server_port = 43001

    def __init__(self) -> None:
        self.aborted = False
        self.finished = False

    def abort(self) -> None:
        self.aborted = True

    def finish(self, *, timeout_seconds: int) -> ProductionNetworkQualificationServiceResult:
        assert timeout_seconds == 30
        self.finished = True
        return ProductionNetworkQualificationServiceResult(
            bind_address=self.bind_address,
            dns_server_port=self.dns_server_port,
            tcp_server_port=self.tcp_server_port,
            dns_requests=1,
            tcp_connections=1,
            dns_query_sha256=hashlib.sha256(
                NETWORK_CHANNEL_QUALIFICATION_DNS_QUERY_V01
            ).hexdigest(),
            dns_response_sha256=hashlib.sha256(
                dns_response(NETWORK_CHANNEL_QUALIFICATION_DNS_QUERY_V01)
            ).hexdigest(),
        )


def owned_ready(expected_type: type) -> object:
    value = object.__new__(expected_type)
    object.__setattr__(value, "ready", ready())
    return value


def terminal_result(
    *,
    exit_code: int | None = 0,
    termination: ProductionWorkloadTermination = ProductionWorkloadTermination.EXITED,
) -> ProductionEventStreamTerminalResult:
    return ProductionEventStreamTerminalResult(
        workload=ProductionWorkloadExecutionObservation(
            run_id=ready().run_id,
            workload_release_sha256="a" * 64,
            observed_at_utc=datetime(2026, 10, 15, tzinfo=timezone.utc),
            termination=termination,
            exit_code=exit_code,
            reason_code=(
                "workload-timeout"
                if termination is ProductionWorkloadTermination.TIMED_OUT
                else None
            ),
        ),
        process=None,
        filesystem=None,
        network=None,
        apptainer=None,
        slurm_handoff=None,
        failure_codes=(),
    )


def test_transaction_wires_dynamic_ports_and_seals_service_truth(tmp_path: Path) -> None:
    configured = configuration(tmp_path)
    service = Service()
    captured: dict[str, object] = {}
    live = owned_ready(ProductionSevenChannelLiveInputs)
    released = object.__new__(ProductionSevenChannelReleasedWorkload)
    terminal = terminal_result()

    def activate(activation, runtime):
        captured["activation"] = activation
        captured["runtime"] = runtime
        return live

    def release(**kwargs):
        captured["release"] = kwargs
        return released

    def finalize(**kwargs):
        captured["terminal"] = kwargs
        truth = (
            configured.activation_template.launch.barrier_root
            / configured.workload_truth_relative_path
        )
        truth.write_bytes(truth_payload(service.dns_server_port, service.tcp_server_port))
        return terminal

    result = run_production_seven_channel_qualification(
        configured,
        service_starter=lambda **kwargs: service,
        activator=activate,
        releaser=release,
        finalizer=finalize,
    )

    command = captured["activation"].launch.command_argv
    assert command == (
        str(configured.workload_path),
        str(service.dns_server_port),
        str(service.tcp_server_port),
        str(
            configured.activation_template.launch.barrier_root
            / configured.workload_truth_relative_path
        ),
    )
    assert captured["runtime"].dns_server_port == service.dns_server_port
    assert captured["release"]["command_argv"] == command
    assert result.live is live
    assert result.released is released
    assert result.terminal is terminal
    assert result.service == read_production_network_qualification_service_result(
        tmp_path / configured.service_result_relative_path
    )
    assert result.workload.dns_port == service.dns_server_port
    assert verify_production_workflow_state_source(
        configured.workflow_state.destination
    ) == result.workflow_state
    assert service.finished is True
    assert service.aborted is False


def test_timeout_mode_is_bound_into_the_released_command(tmp_path: Path) -> None:
    configured = replace(
        configuration(tmp_path),
        workload_completion_mode=ProductionWorkloadCompletionMode.HOLD_AFTER_TRUTH,
    )
    service = Service()
    captured: dict[str, object] = {}
    live = owned_ready(ProductionSevenChannelLiveInputs)
    released = object.__new__(ProductionSevenChannelReleasedWorkload)
    terminal = terminal_result()

    def activate(activation, runtime):
        del runtime
        captured["activation"] = activation
        return live

    def release(**kwargs):
        captured["release"] = kwargs
        return released

    def finalize(**kwargs):
        del kwargs
        truth = (
            configured.activation_template.launch.barrier_root
            / configured.workload_truth_relative_path
        )
        truth.write_bytes(truth_payload(service.dns_server_port, service.tcp_server_port))
        return terminal

    run_production_seven_channel_qualification(
        configured,
        service_starter=lambda **kwargs: service,
        activator=activate,
        releaser=release,
        finalizer=finalize,
    )

    command = captured["activation"].launch.command_argv
    assert command[-1] == "--hold-after-truth"
    assert captured["release"]["command_argv"] == command


def test_timeout_retains_recoverable_results_without_claiming_task_success(
    tmp_path: Path,
) -> None:
    configured = replace(
        configuration(tmp_path),
        workload_completion_mode=ProductionWorkloadCompletionMode.HOLD_AFTER_TRUTH,
    )
    service = Service()
    live = owned_ready(ProductionSevenChannelLiveInputs)
    released = object.__new__(ProductionSevenChannelReleasedWorkload)
    terminal = terminal_result(
        exit_code=None,
        termination=ProductionWorkloadTermination.TIMED_OUT,
    )

    def finalize(**kwargs):
        del kwargs
        truth = (
            configured.activation_template.launch.barrier_root
            / configured.workload_truth_relative_path
        )
        truth.write_bytes(truth_payload(service.dns_server_port, service.tcp_server_port))
        return terminal

    with pytest.raises(
        ProductionSevenChannelQualificationLinuxError,
        match="workload execution did not succeed",
    ) as captured:
        run_production_seven_channel_qualification(
            configured,
            service_starter=lambda **kwargs: service,
            activator=lambda *args: live,
            releaser=lambda **kwargs: released,
            finalizer=finalize,
        )

    assert captured.value.result is not None
    assert captured.value.result.terminal is terminal
    assert captured.value.result.service is not None
    assert captured.value.result.workload is not None
    assert captured.value.result.workflow_state is None
    assert service.finished is True


def test_activation_failure_aborts_the_owned_peer_service(tmp_path: Path) -> None:
    configured = configuration(tmp_path)
    service = Service()

    with pytest.raises(
        ProductionSevenChannelQualificationLinuxError,
        match="activation or release failed",
    ) as captured:
        run_production_seven_channel_qualification(
            configured,
            service_starter=lambda **kwargs: service,
            activator=lambda *args: (_ for _ in ()).throw(RuntimeError("activation")),
        )

    assert isinstance(captured.value.__cause__, RuntimeError)
    assert str(captured.value) == (
        "seven-channel activation or release failed: activation"
    )
    assert service.aborted is True
    assert configured.workflow_state.destination.with_name(
        f"{configured.workflow_state.destination.name}.partial"
    ).is_dir()


def test_terminal_failure_still_finishes_and_publishes_service_truth(
    tmp_path: Path,
) -> None:
    configured = configuration(tmp_path)
    service = Service()
    live = owned_ready(ProductionSevenChannelLiveInputs)
    released = object.__new__(ProductionSevenChannelReleasedWorkload)
    terminal = terminal_result()

    def finalize(**kwargs):
        del kwargs
        truth = (
            configured.activation_template.launch.barrier_root
            / configured.workload_truth_relative_path
        )
        truth.write_bytes(truth_payload(service.dns_server_port, service.tcp_server_port))
        raise ProductionEventStreamTerminalLinuxError("terminal", terminal)

    with pytest.raises(
        ProductionSevenChannelQualificationLinuxError,
        match="terminal qualification failed",
    ) as captured:
        run_production_seven_channel_qualification(
            configured,
            service_starter=lambda **kwargs: service,
            activator=lambda *args: live,
            releaser=lambda **kwargs: released,
            finalizer=finalize,
        )

    assert captured.value.result is not None
    assert captured.value.result.terminal is terminal
    assert captured.value.result.service is not None
    assert str(captured.value) == "terminal qualification failed: terminal=terminal"
    assert service.finished is True


def test_workload_truth_must_match_service_ports_and_ready_subject(tmp_path: Path) -> None:
    configured = configuration(tmp_path)
    service = Service()
    live = owned_ready(ProductionSevenChannelLiveInputs)
    released = object.__new__(ProductionSevenChannelReleasedWorkload)
    terminal = terminal_result()

    def finalize(**kwargs):
        del kwargs
        truth = (
            configured.activation_template.launch.barrier_root
            / configured.workload_truth_relative_path
        )
        truth.write_bytes(truth_payload(service.dns_server_port + 1, service.tcp_server_port))
        return terminal

    with pytest.raises(
        ProductionSevenChannelQualificationLinuxError,
        match="workload truth disagrees",
    ):
        run_production_seven_channel_qualification(
            configured,
            service_starter=lambda **kwargs: service,
            activator=lambda *args: live,
            releaser=lambda **kwargs: released,
            finalizer=finalize,
        )


def test_service_terminal_digest_substitution_fails_closed(tmp_path: Path) -> None:
    configured = configuration(tmp_path)

    class ChangedService(Service):
        def finish(self, *, timeout_seconds: int) -> ProductionNetworkQualificationServiceResult:
            value = super().finish(timeout_seconds=timeout_seconds)
            return replace(value, dns_query_sha256="f" * 64)

    service = ChangedService()
    live = owned_ready(ProductionSevenChannelLiveInputs)
    released = object.__new__(ProductionSevenChannelReleasedWorkload)
    terminal = terminal_result()

    def finalize(**kwargs):
        del kwargs
        truth = (
            configured.activation_template.launch.barrier_root
            / configured.workload_truth_relative_path
        )
        truth.write_bytes(truth_payload(service.dns_server_port, service.tcp_server_port))
        return terminal

    with pytest.raises(
        ProductionSevenChannelQualificationLinuxError,
        match="terminal qualification failed: service",
    ):
        run_production_seven_channel_qualification(
            configured,
            service_starter=lambda **kwargs: service,
            activator=lambda *args: live,
            releaser=lambda **kwargs: released,
            finalizer=finalize,
        )

    assert service.aborted is True


def test_configuration_rejects_overlapping_qualification_evidence(
    tmp_path: Path,
) -> None:
    configured = configuration(tmp_path)

    with pytest.raises(
        ProductionSevenChannelQualificationLinuxError,
        match="destinations overlap",
    ):
        replace(
            configured,
            service_result_relative_path=(
                configured.terminal.network_capture_relative_path
            ),
        )


def test_transaction_rejects_a_writable_workload_before_service_start(
    tmp_path: Path,
) -> None:
    configured = configuration(tmp_path)
    configured.workload_path.chmod(0o755)
    started = False

    def start(**kwargs):
        del kwargs
        nonlocal started
        started = True
        return Service()

    with pytest.raises(
        ProductionSevenChannelQualificationLinuxError,
        match="unavailable or unsafe",
    ):
        run_production_seven_channel_qualification(
            configured,
            service_starter=start,
        )

    assert started is False


def test_transaction_rejects_nonzero_workload_exit_after_retaining_truth(
    tmp_path: Path,
) -> None:
    configured = configuration(tmp_path)
    service = Service()
    live = owned_ready(ProductionSevenChannelLiveInputs)
    released = object.__new__(ProductionSevenChannelReleasedWorkload)
    terminal = terminal_result(exit_code=9)

    def finalize(**kwargs):
        del kwargs
        truth = (
            configured.activation_template.launch.barrier_root
            / configured.workload_truth_relative_path
        )
        truth.write_bytes(truth_payload(service.dns_server_port, service.tcp_server_port))
        return terminal

    with pytest.raises(
        ProductionSevenChannelQualificationLinuxError,
        match="workload execution did not succeed",
    ) as captured:
        run_production_seven_channel_qualification(
            configured,
            service_starter=lambda **kwargs: service,
            activator=lambda *args: live,
            releaser=lambda **kwargs: released,
            finalizer=finalize,
        )

    assert captured.value.result is not None
    assert captured.value.result.terminal is terminal
    assert captured.value.result.workload.dns_port == service.dns_server_port
    assert service.finished is True
