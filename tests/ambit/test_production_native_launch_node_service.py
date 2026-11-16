from __future__ import annotations

import inspect
import json
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.ambit.production_native_launch_client import (
    ProductionNativeJobFinalizationRequest,
    ProductionNativeLaunchClientRequest,
    encode_production_native_job_finalization_request,
    encode_production_native_launch_client_request,
)
from src.ambit import production_native_launch_service_cli as service


def test_failure_summary_is_bounded_single_line_and_retains_causes() -> None:
    try:
        try:
            raise ValueError("rank stream\ndigest disagrees " + ("x" * 600))
        except ValueError as cause:
            raise RuntimeError("transfer failed") from cause
    except RuntimeError as error:
        summary = service._failure_summary(error)

    assert summary.startswith(
        "RuntimeError: transfer failed; caused_by=ValueError: "
        "rank stream digest disagrees"
    )
    assert "\n" not in summary
    assert len(summary.encode("utf-8")) <= 512


def test_service_failure_report_retains_nested_cause(capsys) -> None:
    try:
        try:
            raise ValueError("run binding is unsafe")
        except ValueError as cause:
            raise RuntimeError("measurement selector or allocation disagrees") from cause
    except RuntimeError as error:
        service._report_service_failure(
            "ambit-native-launch-coordinator-v01", error
        )

    assert capsys.readouterr().err == (
        "ambit-native-launch-coordinator-v01: RuntimeError: "
        "measurement selector or allocation disagrees; caused_by=ValueError: "
        "run binding is unsafe\n"
    )


def test_transfer_preparation_failure_retains_bounded_cause(monkeypatch) -> None:
    key = ("run-native-001", 1, 14380, 0)
    terminal = SimpleNamespace(
        node_name="white-lion-node1",
        qualified=True,
    )

    class Lifecycle:
        def load_terminal(self, **_values):
            return terminal

        def evidence_roots(self):
            return Path("/coordination"), Path("/seal")

    monkeypatch.setattr(
        service,
        "build_production_native_node_evidence_bundle",
        lambda **_values: (_ for _ in ()).throw(
            service.ProductionNativeEvidenceTransferError(
                "event stream rank coverage is incomplete"
            )
        ),
    )

    with pytest.raises(
        service.ProductionNativeLaunchServiceError,
        match=(
            "node evidence transfer preparation failed: "
            "ProductionNativeEvidenceTransferError: "
            "event stream rank coverage is incomplete"
        ),
    ):
        service._node_request(
            encode_production_native_launch_client_request(
                ProductionNativeLaunchClientRequest(
                    action="finalize",
                    run_id="run-native-001",
                    attempt_ordinal=1,
                    job_id=14380,
                    step_number=0,
                )
            ),
            arguments=SimpleNamespace(timeout_seconds=5),
            context=object(),
            lifecycle=Lifecycle(),
            admissions={key: {}},
            admissions_lock=threading.Condition(),
            activations={key: "ready"},
            terminals={key: terminal},
        )


def test_combined_service_dispatches_every_sensor_lifecycle_action() -> None:
    source = inspect.getsource(service.main)
    assert '{"activate", "finalize", "register-rank"}' in source


@pytest.mark.parametrize("failure", ["transport", "response"])
def test_terminal_ack_failure_releases_finalization_and_reuses_retained_terminal(
    monkeypatch, failure,
) -> None:
    from datetime import datetime, timezone
    from src.ambit.schemas.production_distributed_capture import ProductionNodeCaptureTerminal

    key = ("run-native-001", 1, 14380, 0)
    terminal = ProductionNodeCaptureTerminal(
        run_id=key[0], job_id=key[2], node_name="white-lion-node1",
        boot_id="11111111-2222-4333-8444-555555555555",
        evidence_manifest_sha256="a" * 64, sensor_bundle_outcome_sha256="b" * 64,
        qualified=True, failure_codes=(),
        finished_at_utc=datetime(2026, 10, 30, 12, tzinfo=timezone.utc),
    )

    class Lifecycle:
        def load_terminal(self, **_):
            return terminal

        def finalize(self, **_):
            pytest.fail("Already sealed sensors must not be finalized again")

        def evidence_roots(self):
            return Path("/coordination"), Path("/seal")

    forwarded = []
    def forward(payload, *_):
        forwarded.append(payload)
        if len(forwarded) == 1:
            if failure == "transport":
                raise OSError("coordinator acknowledgement unavailable")
            return _response({"disposition": "wrong-response", "verification": "pass"})
        return _response({"disposition": "terminal-retained", "verification": "pass"})

    monkeypatch.setattr(service, "build_production_native_node_evidence_bundle", lambda **_: object())
    monkeypatch.setattr(service, "transfer_production_native_node_evidence_bundle", lambda **_: None)
    monkeypatch.setattr(service, "_forward_to_coordinator", forward)
    states, terminals = {key: "ready"}, {}
    args = dict(arguments=SimpleNamespace(timeout_seconds=0.01), context=object(),
                lifecycle=Lifecycle(), admissions={key: {}}, admissions_lock=threading.Condition(),
                activations=states, terminals=terminals)
    payload = encode_production_native_launch_client_request(ProductionNativeLaunchClientRequest(
        action="finalize", run_id=key[0], attempt_ordinal=key[1], job_id=key[2], step_number=key[3]))
    with pytest.raises(service.ProductionNativeLaunchServiceError):
        service._node_request(payload, **args)
    assert states[key] == "terminal-pending-transfer"
    assert terminals[key] == terminal
    assert json.loads(service._node_request(payload, **args))["disposition"] == "finalized"
    assert states[key] == "terminal-qualified"
    assert len(forwarded) == 2


def _response(value: dict[str, object]) -> bytes:
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()


def test_first_local_rank_activates_once_before_registration(monkeypatch) -> None:
    admission = {
        "allocated_nodes": ["white-lion-node1", "white-lion-node2"],
        "attempt_ordinal": 1,
        "cluster_name": "white-lion",
        "disposition": "admitted",
        "expected_task_count": 4,
        "job_id": 14380,
        "plan_created_at_utc": "2026-10-30T12:00:00Z",
        "request_sha256": "a" * 64,
        "run_id": "run-native-001",
        "step_number": 0,
        "verification": "pass",
        "workload_image_sha256": "b" * 64,
        "workload_command_argv_sha256": "c" * 64,
        "apptainer_executable_sha256": "d" * 64,
    }
    forwarded: list[str] = []

    def forward(payload, arguments, context):
        request = service.decode_production_native_launch_client_request(payload)
        forwarded.append(request.action)
        if request.action == "probe":
            return _response(admission)
        return _response({
            "disposition": "ready" if request.action == "ready" else "registered",
            "verification": "pass",
        })

    class Lifecycle:
        calls: list[dict[str, object]] = []
        rank_calls: list[dict[str, object]] = []

        def activate(self, **values):
            self.calls.append(values)

        def register_rank(self, **values):
            self.rank_calls.append(values)

    monkeypatch.setattr(service, "_forward_to_coordinator", forward)
    arguments = SimpleNamespace(timeout_seconds=5)
    admissions: dict[tuple[str, int, int, int], dict[str, object]] = {}
    condition = threading.Condition()
    activations: dict[tuple[str, int, int, int], str] = {}
    lifecycle = Lifecycle()

    service._node_request(
        encode_production_native_launch_client_request(
            ProductionNativeLaunchClientRequest(
                action="probe", run_id="run-native-001", attempt_ordinal=1,
                job_id=14380, step_number=0
            )
        ),
        arguments=arguments,
        context=object(),
        lifecycle=lifecycle,
        admissions=admissions,
        admissions_lock=condition,
        activations=activations,
    )
    result = service._node_request(
        encode_production_native_launch_client_request(
            ProductionNativeLaunchClientRequest(
                action="register",
                run_id="run-native-001",
                attempt_ordinal=1,
                job_id=14380,
                step_number=0,
                global_task_id=0,
                local_task_id=0,
                task_pid=9000,
                callback_monotonic_ns=5000,
            )
        ),
        arguments=arguments,
        context=object(),
        lifecycle=lifecycle,
        admissions=admissions,
        admissions_lock=condition,
        activations=activations,
    )

    assert json.loads(result)["disposition"] == "registered"
    assert len(lifecycle.calls) == 1
    assert lifecycle.calls[0]["workload_image_sha256"] == "b" * 64
    assert lifecycle.calls[0]["workload_command_argv_sha256"] == "c" * 64
    assert lifecycle.calls[0]["apptainer_executable_sha256"] == "d" * 64
    assert activations[("run-native-001", 1, 14380, 0)] == "ready"
    assert forwarded == ["probe", "ready", "register"]

    result = service._node_request(
        encode_production_native_launch_client_request(
            ProductionNativeLaunchClientRequest(
                action="register",
                run_id="run-native-001",
                attempt_ordinal=1,
                job_id=14380,
                step_number=0,
                global_task_id=1,
                local_task_id=1,
                task_pid=9001,
                callback_monotonic_ns=5001,
            )
        ),
        arguments=arguments,
        context=object(),
        lifecycle=lifecycle,
        admissions=admissions,
        admissions_lock=condition,
        activations=activations,
    )

    assert json.loads(result)["disposition"] == "registered"
    assert lifecycle.rank_calls == [
        {
            "job_id": 14380,
            "step_number": 0,
            "local_task_id": 1,
            "task_pid": 9001,
        }
    ]
    assert forwarded[-1] == "register"


def test_authorization_retains_root_observed_apptainer_invocation(
    monkeypatch, tmp_path: Path
) -> None:
    key = ("run-native-001", 1, 14380, 0)
    admission = {
        "cluster_name": "white-lion",
        "apptainer_executable_sha256": "a" * 64,
        "workload_image_sha256": "b" * 64,
        "workload_command_argv_sha256": "c" * 64,
    }
    invocation = object()
    observed: list[dict[str, object]] = []
    retained: list[tuple[Path, object]] = []

    class Lifecycle:
        def evidence_roots(self):
            return tmp_path / "coordination", tmp_path / "seal"

    monkeypatch.setattr(
        service,
        "observe_production_native_apptainer_invocation",
        lambda **values: observed.append(values) or invocation,
    )
    monkeypatch.setattr(
        service,
        "write_production_native_apptainer_invocation",
        lambda path, value: retained.append((path, value)),
    )
    monkeypatch.setattr(
        service,
        "_forward_to_coordinator",
        lambda *_values: _response(
            {"disposition": "authorized", "verification": "pass"}
        ),
    )

    result = service._node_request(
        encode_production_native_launch_client_request(
            ProductionNativeLaunchClientRequest(
                action="authorize",
                run_id="run-native-001",
                attempt_ordinal=1,
                job_id=14380,
                step_number=0,
                global_task_id=3,
                local_task_id=1,
                task_pid=9001,
                callback_monotonic_ns=5001,
                job_argv=(
                    "/usr/bin/apptainer",
                    "exec",
                    "--pwd",
                    "/work",
                    "/images/lammps.sif",
                    "/opt/lmp",
                ),
            )
        ),
        arguments=SimpleNamespace(timeout_seconds=5),
        context=object(),
        lifecycle=Lifecycle(),
        admissions={key: admission},
        admissions_lock=threading.Condition(),
        activations={key: "ready"},
    )

    assert json.loads(result)["disposition"] == "authorized"
    assert observed[0]["expected_apptainer_sha256"] == "a" * 64
    assert observed[0]["expected_image_sha256"] == "b" * 64
    assert observed[0]["expected_workload_argv_sha256"] == "c" * 64
    assert retained == [
        (
            tmp_path
            / "coordination/job_14380/step_0/invocations"
            / f"{service.os.uname().nodename}.1.json",
            invocation,
        )
    ]


def test_authorization_waits_for_sensor_activation(monkeypatch) -> None:
    key = ("run-native-001", 1, 14380, 0)
    admission = {"cluster_name": "white-lion"}
    activations = {key: "activating"}
    waited: list[float] = []
    retained: list[dict[str, object]] = []

    class ReadyCondition:
        def __enter__(self):
            return self

        def __exit__(self, *_values):
            return False

        def wait(self, timeout: float) -> bool:
            waited.append(timeout)
            activations[key] = "ready"
            return True

    monkeypatch.setattr(
        service,
        "_retain_apptainer_invocation",
        lambda **values: retained.append(values),
    )
    monkeypatch.setattr(
        service,
        "_forward_to_coordinator",
        lambda *_values: _response(
            {"disposition": "authorized", "verification": "pass"}
        ),
    )

    result = service._node_request(
        encode_production_native_launch_client_request(
            ProductionNativeLaunchClientRequest(
                action="authorize",
                run_id="run-native-001",
                attempt_ordinal=1,
                job_id=14380,
                step_number=0,
                global_task_id=0,
                local_task_id=0,
                task_pid=9000,
                callback_monotonic_ns=5000,
                job_argv=("/usr/bin/apptainer", "exec", "/image", "/worker"),
            )
        ),
        arguments=SimpleNamespace(timeout_seconds=5),
        context=object(),
        lifecycle=object(),
        admissions={key: admission},
        admissions_lock=ReadyCondition(),  # type: ignore[arg-type]
        activations=activations,
    )

    assert json.loads(result)["disposition"] == "authorized"
    assert waited == [5.0]
    assert retained[0]["admission"] == admission


def test_authorization_activation_wait_timeout_fails_closed() -> None:
    key = ("run-native-001", 1, 14380, 0)

    class TimeoutCondition:
        def __enter__(self):
            return self

        def __exit__(self, *_values):
            return False

        def wait(self, _timeout: float) -> bool:
            return False

    with pytest.raises(
        service.ProductionNativeLaunchServiceError,
        match="rank authorization waited past sensor activation",
    ):
        service._node_request(
            encode_production_native_launch_client_request(
                ProductionNativeLaunchClientRequest(
                    action="authorize",
                    run_id="run-native-001",
                    attempt_ordinal=1,
                    job_id=14380,
                    step_number=0,
                    global_task_id=0,
                    local_task_id=0,
                    task_pid=9000,
                    callback_monotonic_ns=5000,
                    job_argv=(
                        "/usr/bin/apptainer", "exec", "/image", "/worker"
                    ),
                )
            ),
            arguments=SimpleNamespace(timeout_seconds=5),
            context=object(),
            lifecycle=object(),
            admissions={key: {"cluster_name": "white-lion"}},
            admissions_lock=TimeoutCondition(),  # type: ignore[arg-type]
            activations={key: "activating"},
        )


def test_job_epilog_finalizes_every_known_step_without_inventing_one(
    monkeypatch,
) -> None:
    finalized: list[int] = []

    class Lifecycle:
        def recoverable_steps(self, **values):
            return ()

        def load_terminal(self, **values):
            raise service.ProductionNativeNodeLifecycleError("not sealed")

        def finalize(self, *, job_id, step_number):
            finalized.append(step_number)
            return SimpleNamespace(
                job_id=job_id,
                run_id="run-native-001",
                node_name="white-lion-node1",
                qualified=True,
            )

        def evidence_roots(self):
            return SimpleNamespace(), SimpleNamespace()

    monkeypatch.setattr(
        service,
        "_finalize_native_step",
        lambda *, key, **_: finalized.append(key[3]),
    )
    key_zero = ("run-native-001", 1, 14380, 0)
    key_one = ("run-native-001", 1, 14380, 1)
    activations = {key_zero: "ready", key_one: "ready"}

    response = service._node_request(
        encode_production_native_job_finalization_request(
            ProductionNativeJobFinalizationRequest(
                run_id="run-native-001", attempt_ordinal=1, job_id=14380
            )
        ),
        arguments=SimpleNamespace(timeout_seconds=65),
        context=object(),
        lifecycle=Lifecycle(),
        admissions={key_zero: {}, key_one: {}},
        admissions_lock=threading.Condition(),
        activations=activations,
    )

    assert json.loads(response) == {
        "disposition": "job-finalized",
        "verification": "pass",
    }
    assert finalized == [0, 1]


def test_job_epilog_recovers_steps_after_resident_service_restart(
    monkeypatch,
) -> None:
    finalized: list[int] = []

    class Lifecycle:
        def recoverable_steps(self, *, run_id, job_id):
            assert run_id == "run-native-001"
            assert job_id == 14380
            return (0, 1)

    monkeypatch.setattr(
        service,
        "_finalize_native_step",
        lambda *, key, **_: finalized.append(key[3]),
    )

    response = service._node_request(
        encode_production_native_job_finalization_request(
            ProductionNativeJobFinalizationRequest(
                run_id="run-native-001", attempt_ordinal=1, job_id=14380
            )
        ),
        arguments=SimpleNamespace(timeout_seconds=65),
        context=object(),
        lifecycle=Lifecycle(),
        admissions={},
        admissions_lock=threading.Condition(),
        activations={},
    )

    assert json.loads(response)["disposition"] == "job-finalized"
    assert finalized == [0, 1]
