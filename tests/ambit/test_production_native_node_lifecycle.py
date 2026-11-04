from __future__ import annotations

import json
import hashlib
import inspect
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.production_native_node_lifecycle import (
    ProductionNativeNodeLifecycle,
    ProductionNativeNodeLifecycleError,
    _run,
    production_native_step_node_root,
)
from src.ambit.production_native_launch_service_cli import _node_request
from src.ambit.schemas.production_distributed_capture import (
    ProductionNodeCaptureTerminal,
)
from src.ambit.storage.json_production_distributed_capture import (
    encode_production_distributed_capture_record,
)


def test_fixed_helper_activates_rank_zero_and_preserves_failed_terminal() -> None:
    calls: list[tuple[str, ...]] = []

    def runner(arguments: tuple[str, ...]) -> bytes:
        calls.append(arguments)
        action = arguments[1]
        payload = {
            "disposition": {
                "activate": "ready",
                "register-rank": "rank-retained",
                "finalize": "terminal",
            }[action],
            "job_id": 14380,
            "step_number": 0,
            "verification": "pass",
        }
        if action == "register-rank":
            payload["local_task_id"] = 1
        if action == "finalize":
            terminal = ProductionNodeCaptureTerminal(
                run_id="run-native-001",
                job_id=14380,
                node_name="white-lion-node1",
                boot_id="11111111-2222-4333-8444-555555555555",
                evidence_manifest_sha256="d" * 64,
                sensor_bundle_outcome_sha256="e" * 64,
                qualified=False,
                failure_codes=("network-service-collector-failed",),
                finished_at_utc=datetime(2026, 10, 30, 12, tzinfo=timezone.utc),
            )
            payload["terminal"] = json.loads(
                encode_production_distributed_capture_record(terminal)
            )
        return (json.dumps(payload, sort_keys=True, separators=(",", ":")) + "\n").encode()

    lifecycle = ProductionNativeNodeLifecycle(
        helper=Path("/opt/ambit/native-sensor-lifecycle-v01.pyz"),
        helper_sha256="a" * 64,
        profile=Path("/etc/ambit/native-sensor-profile.json"),
        profile_sha256="c" * 64,
        verifier=lambda path, digest: True,
        runner=runner,
    )
    lifecycle.activate(
        job_id=14380,
        step_number=0,
        global_task_id=0,
        local_task_id=0,
        task_pid=9000,
        run_id="run-native-001",
        cluster_name="white-lion",
        request_sha256="b" * 64,
        allocated_nodes=("white-lion-node1", "white-lion-node2"),
        expected_task_count=4,
        plan_created_at_utc="2026-10-30T12:00:00Z",
        workload_image_sha256="d" * 64,
        workload_command_argv_sha256="e" * 64,
        apptainer_executable_sha256="f" * 64,
    )
    lifecycle.register_rank(
        job_id=14380,
        step_number=0,
        local_task_id=1,
        task_pid=9001,
    )
    terminal = lifecycle.finalize(job_id=14380, step_number=0)
    assert terminal.node_name == "white-lion-node1"
    assert terminal.qualified is False
    assert terminal.failure_codes == ("network-service-collector-failed",)
    assert calls[0][1] == "activate"
    assert calls[0][calls[0].index("--workload-image-sha256") + 1] == "d" * 64
    assert (
        calls[0][calls[0].index("--workload-command-argv-sha256") + 1]
        == "e" * 64
    )
    assert (
        calls[0][calls[0].index("--apptainer-executable-sha256") + 1]
        == "f" * 64
    )
    assert calls[0][-4:] == (
        "--allocated-node", "white-lion-node1",
        "--allocated-node", "white-lion-node2",
    )
    assert calls[1][1] == "register-rank"
    assert calls[2][1] == "finalize"


def test_profile_roots_are_loaded_from_the_pinned_stable_profile(tmp_path: Path) -> None:
    profile = tmp_path / "profile.json"
    payload = (
        json.dumps(
            {
                "coordination_root": "/var/lib/ambit/production/distributed",
                "seal_root": "/var/lib/ambit/production/native-node-evidence",
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode()
    profile.write_bytes(payload)
    lifecycle = ProductionNativeNodeLifecycle(
        helper=Path("/opt/ambit/native-sensor-lifecycle-v01.pyz"),
        helper_sha256="a" * 64,
        profile=profile,
        profile_sha256=hashlib.sha256(payload).hexdigest(),
        trusted_uid=os.getuid(),
        verifier=lambda path, digest: True,
        runner=lambda arguments: b"{}\n",
    )
    assert lifecycle.evidence_roots() == (
        Path("/var/lib/ambit/production/distributed"),
        Path("/var/lib/ambit/production/native-node-evidence"),
    )


def test_recoverable_steps_are_loaded_from_exact_node_service_records(
    monkeypatch, tmp_path: Path,
) -> None:
    coordination = tmp_path / "coordination"
    seal = tmp_path / "seal"
    profile = tmp_path / "profile.json"
    payload = (
        json.dumps(
            {
                "coordination_root": str(coordination),
                "seal_root": str(seal),
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode()
    profile.write_bytes(payload)
    for step in (0, 1):
        directory = coordination / "job_14380" / f"step_{step}"
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        (directory / "node-service.json").write_bytes(b"configuration\n")
    lifecycle = ProductionNativeNodeLifecycle(
        helper=Path("/opt/ambit/native-sensor-lifecycle-v01.pyz"),
        helper_sha256="a" * 64,
        profile=profile,
        profile_sha256=hashlib.sha256(payload).hexdigest(),
        trusted_uid=os.getuid(),
        verifier=lambda path, digest: True,
        runner=lambda arguments: b"{}\n",
    )
    monkeypatch.setattr(
        "src.ambit.production_native_node_lifecycle."
        "load_and_hash_production_distributed_node_service_configuration",
        lambda **kwargs: (
            type(
                "Configuration",
                (),
                {
                    "run_id": "run-native-001",
                    "job_id": 14380,
                    "step_number": int(
                        kwargs["path"].parent.name.removeprefix("step_")
                    ),
                    "node_name": os.uname().nodename,
                },
            )(),
            "a" * 64,
        ),
    )

    assert lifecycle.recoverable_steps(
        run_id="run-native-001", job_id=14380
    ) == (0, 1)


def test_runtime_and_transfer_roots_are_disjoint_for_each_normal_step() -> None:
    root = Path("/var/lib/ambit/production/native-node-runtime")

    step_zero = production_native_step_node_root(
        root=root,
        job_id=14388,
        step_number=0,
        node_name="white-lion-node1",
    )
    step_one = production_native_step_node_root(
        root=root,
        job_id=14388,
        step_number=1,
        node_name="white-lion-node1",
    )

    assert step_zero == root / "job_14388/step_0/white-lion-node1"
    assert step_one == root / "job_14388/step_1/white-lion-node1"
    assert step_zero != step_one
    assert "production_native_step_node_root(" in inspect.getsource(_node_request)


def test_helper_failure_retains_bounded_exact_stderr_diagnostic(monkeypatch) -> None:
    diagnostic = b"ambit-native-sensor-lifecycle-v01: supervisor activation failed\n"

    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args=args[0], returncode=65, stdout=b"", stderr=diagnostic
        ),
    )

    with pytest.raises(ProductionNativeNodeLifecycleError) as raised:
        _run(("/opt/ambit/native-sensor-lifecycle-v01.pyz", "activate"))

    assert str(raised.value) == (
        "sensor lifecycle helper failed: returncode=65 stderr_size=64 "
        "stderr_sha256=a4f47ee8fb9bc250ac5a4842dfb7c74744e68d66786e0a2e50205db5763bfb8b "
        "stderr_prefix_base64=YW1iaXQtbmF0aXZlLXNlbnNvci1saWZlY3ljbGUtdjAxOiBzdXBlcnZpc29yIGFjdGl2YXRpb24gZmFpbGVkCg== "
        "stderr_truncated=false"
    )


def test_helper_failure_diagnostic_is_bounded_and_binds_all_stderr(monkeypatch) -> None:
    diagnostic = b"x" * 5000

    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args=args[0], returncode=1, stdout=b"", stderr=diagnostic
        ),
    )

    with pytest.raises(ProductionNativeNodeLifecycleError) as raised:
        _run(("/opt/ambit/native-sensor-lifecycle-v01.pyz", "activate"))

    message = str(raised.value)
    assert "stderr_size=5000" in message
    assert (
        "stderr_sha256=c59d3c0480cc2d71d8f646e735e92da65450311eec46e81a5db8c7e6e8a92054"
        in message
    )
    assert "stderr_truncated=true" in message
    assert len(message) < 5700

