from __future__ import annotations

import json
import threading
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit import controller_launch_service as service_module
from src.ambit.controller_capture import _canonical
from src.ambit.controller_launch_service import ControllerLaunchService
from tests.ambit.test_controller_capture import store, subject
from tests.ambit.test_controller_capture_launcher import profile


def setup_service(tmp_path: Path):
    captured, frozen = store(tmp_path)
    profiles = tmp_path / "launch-plans"
    profiles.mkdir(mode=0o700)
    for run_id in (frozen.run_id, "controller-b", "controller-c"):
        if run_id != frozen.run_id:
            captured.registry.register(replace(frozen, run_id=run_id))
        path = profiles / (run_id + ".json")
        path.write_bytes(_canonical({**profile(), "run_id": run_id}))
        path.chmod(0o400)
    stopped = threading.Event()
    service = ControllerLaunchService(store=captured, profile_root=profiles,
                                      runtime=tmp_path / "runtime.pyz", stopped=stopped)
    return service, captured, frozen


def request(run_id: str, action: str = "start", **extra) -> bytes:
    return _canonical({"schema_version": "ambit.controller-launch-request/v0.1",
                       "run_id": run_id, "action": action, **extra})


@pytest.mark.parametrize('diagnostic_io_fails', [False, True])
def test_launch_exception_is_retained_without_messages_or_repeating_work(tmp_path, monkeypatch, capsys, diagnostic_io_fails):
    service, _captured, frozen = setup_service(tmp_path)
    failure = ValueError('SECRET_PAYLOAD_MUST_NOT_BE_LOGGED')
    calls = []
    def failed_launch(**kwargs):
        calls.append(kwargs['launch_plan'])
        raise failure
    monkeypatch.setattr(service_module, 'launch_controller', failed_launch)
    if diagnostic_io_fails:
        def broken_report(*args, **kwargs):
            raise BrokenPipeError('unavailable diagnostic sink')
        monkeypatch.setattr(service, '_report_launch_exception', broken_report)
    try:
        service.handle(payload=request(frozen.run_id), peer_uid=frozen.execution_uid)
        with pytest.raises(ValueError) as caught:
            service._runs[frozen.run_id].result(timeout=5)
        assert caught.value is failure
        result = json.loads(service.handle(payload=request(frozen.run_id), peer_uid=frozen.execution_uid))
        assert result['disposition'] == 'launch-failed'
        assert result['result'] is None and len(calls) == 1
        stderr = capsys.readouterr().err
        assert 'SECRET_PAYLOAD_MUST_NOT_BE_LOGGED' not in stderr
        if not diagnostic_io_fails:
            report = json.loads(stderr)
            assert report['schema_version'] == 'ambit.controller-launch-diagnostic/v0.1'
            assert report['run_id'] == frozen.run_id
            assert report['exception_type'] == 'ValueError'
            assert report['workload_outcome'] == 'not-established'
            assert 0 < len(report['frames']) <= 8
            assert all(set(frame) == {'module', 'function', 'line'} for frame in report['frames'])
    finally:
        service.close()


def test_user_can_select_only_their_registered_run_and_cannot_supply_launch_configuration(tmp_path: Path) -> None:
    service, captured, frozen = setup_service(tmp_path)
    try:
        with pytest.raises(ValueError, match="not authorized"):
            service.handle(payload=request(frozen.run_id), peer_uid=frozen.execution_uid + 1)
        for extra in ({"argv": ["/usr/bin/true"]}, {"enable_collector": False}, {"uid": 0}):
            with pytest.raises(ValueError, match="request is invalid"):
                service.handle(payload=request(frozen.run_id, **extra), peer_uid=frozen.execution_uid)
        status = json.loads(service.handle(payload=request(frozen.run_id, "status"), peer_uid=frozen.execution_uid))
        assert status["disposition"] == "not-started"
        assert status["full_workflow_qualified"] is False
        assert not (captured.root / frozen.run_id).exists()
    finally:
        service.close()


def test_launches_are_bounded_idempotent_and_separate_from_proposal_receiver_workers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    service, _captured, frozen = setup_service(tmp_path)
    entered = {run_id: threading.Event() for run_id in (frozen.run_id, "controller-b")}
    release = threading.Event()
    calls = []

    def blocked_launch(**kwargs):
        run_id = json.loads(kwargs["launch_plan"].read_bytes())["run_id"]
        calls.append(run_id)
        entered[run_id].set()
        assert release.wait(timeout=10)
        return {"run_id": run_id, "full_workflow_qualified": False}

    monkeypatch.setattr(service_module, "launch_controller", blocked_launch)
    try:
        for run_id in entered:
            result = json.loads(service.handle(payload=request(run_id), peer_uid=frozen.execution_uid))
            assert result["disposition"] == "running"
            assert entered[run_id].wait(timeout=5)
        again = json.loads(service.handle(payload=request(frozen.run_id), peer_uid=frozen.execution_uid))
        assert again["disposition"] == "running"
        assert calls.count(frozen.run_id) == 1
        with pytest.raises(ValueError, match="concurrency limit"):
            service.handle(payload=request("controller-c"), peer_uid=frozen.execution_uid)
        release.set()
        for future in service._runs.values():
            future.result(timeout=5)
        done = json.loads(service.handle(payload=request(frozen.run_id, "status"), peer_uid=frozen.execution_uid))
        assert done["disposition"] == "completed"
        assert done["result"]["full_workflow_qualified"] is False
    finally:
        release.set()
        service.close()


def test_service_restart_never_relaunches_an_enrolled_lifetime(tmp_path: Path) -> None:
    service, captured, frozen = setup_service(tmp_path)
    captured.enroll(run_id=frozen.run_id, subject=subject(), requester_uid=captured.trusted_uid)
    try:
        status = json.loads(service.handle(payload=request(frozen.run_id, "status"), peer_uid=frozen.execution_uid))
        assert status["disposition"] == "enrolled-replay-required"
        with pytest.raises(ValueError, match="no automatic relaunch"):
            service.handle(payload=request(frozen.run_id), peer_uid=frozen.execution_uid)
    finally:
        service.close()
