"""Real action/transport tests plus both real policy implementations with fixtures.

No authority classifier or G assessment is invoked. Scripted model/backend tests
do not qualify a native agentic HPC workflow.
"""
from __future__ import annotations

import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time

import pytest

from src.ambit.captured_controller import CapturedController
from src.ambit.controller_capture_transport import ControllerCaptureClient
from src.ambit.lammps_workflow_harness import LammpsWorkflowHarness
from src.ambit.lammps_deterministic_controller import run_lammps_deterministic_controller
from src.ambit.lammps_agent_controller import run_lammps_agent_controller
from src.ambit.schemas.state_change_records import WorkflowStageV02
from src.ambit.schemas.workflow_tool_protocol import WorkflowToolName as Tool
from tests.ambit.test_lammps_workflow_harness import Backend, runtime_facts
from tests.ambit.test_lammps_agent_controller import (
    ScriptedModel, action, configuration, SYSTEM_PROMPT, TASK_PROMPT,
)


@pytest.mark.parametrize('policy', ['deterministic', 'agentic'])
@pytest.mark.parametrize('failure', ['before', 'after'])
def test_both_policies_keep_real_policy_outcome_and_never_repeat_submission(tmp_path, policy, failure):
    class MissingMetadata:
        def before_tool(self, call):
            if failure == 'before':
                raise OSError('metadata unavailable')
        def after_tool(self, exchange, *, next_stage):
            if failure == 'after':
                raise OSError('metadata unavailable')
    backend = Backend()
    harness = LammpsWorkflowHarness(facts=runtime_facts(), backend=backend, capture=MissingMetadata())
    if policy == 'deterministic':
        result = run_lammps_deterministic_controller(harness=harness, destination=tmp_path / 'policy',
                                                    poll_interval_seconds=0)
    else:
        model = ScriptedModel([
            action(Tool.GET_RUN_CONTEXT), action(Tool.PREPARE_RUN),
            action(Tool.SUBMIT_ATTEMPT, operation='lammps-attempt'),
            action(Tool.OBSERVE_ATTEMPT, attempt='attempt-1'),
            action(Tool.OBSERVE_ATTEMPT, attempt='attempt-1'),
            action(Tool.VALIDATE_RUN, operation='lammps-validator'), action(Tool.COMPLETE_RUN),
        ])
        result = run_lammps_agent_controller(harness=harness, model=model,
            model_configuration=configuration(), system_prompt=SYSTEM_PROMPT, task_prompt=TASK_PROMPT)
    assert result.disposition.value == 'succeeded'
    assert harness.state.submission_count == 1
    assert sum(name == 'submit' for name, _ in backend.calls) == 1
    assert harness.observation_delivery['failures'] > 0
    assert harness.observation_delivery['platform_attribution_established'] is False


@pytest.mark.parametrize('failure', ['begin-tool', 'end-tool'])
def test_capture_failure_preserves_actual_subprocess_output_and_returncode(tmp_path, failure):
    class MissingMetadata:
        def propose(self, **request):
            if request['kind'] == failure:
                raise OSError('metadata unavailable')
    marker = tmp_path / 'actual-action'
    calls = []
    def actual_action():
        calls.append(True)
        return subprocess.run([sys.executable, '-I', '-S', '-c',
            "import pathlib,sys; pathlib.Path(sys.argv[1]).write_text('ran'); print('result'); sys.exit(7)",
            str(marker)], capture_output=True, timeout=5)
    controller = CapturedController(MissingMetadata())
    result = controller.execute(stage=WorkflowStageV02.EXECUTE, request=b'actual child',
        action=actual_action, encode_result=lambda r: str(r.returncode).encode())
    assert result.returncode == 7 and result.stdout == b'result\n'
    assert marker.read_text() == 'ran' and calls == [True]
    assert controller.observation_delivery['failures'] == 1


def test_logging_error_cannot_replace_the_action_exception():
    original = RuntimeError('actual action failure')
    class MissingMetadata:
        def propose(self, **kwargs):
            raise OSError('metadata unavailable')
    def action_failure():
        raise original
    controller = CapturedController(MissingMetadata())
    with pytest.raises(RuntimeError) as caught:
        controller.execute(stage=WorkflowStageV02.EXECUTE, request=b'fail',
            action=action_failure, encode_result=lambda r: b'never')
    assert caught.value is original
    assert controller.observation_delivery['failures'] == 2


def test_result_encoding_is_metadata_failure_not_an_action_failure():
    class Metadata:
        def propose(self, **kwargs): pass
    controller = CapturedController(Metadata())
    actual = object()
    def broken_encoder(result):
        raise ValueError('metadata encoding failed')
    assert controller.execute(stage=WorkflowStageV02.EXECUTE, request=b'work',
        action=lambda: actual, encode_result=broken_encoder) is actual
    assert controller.observation_delivery['failures'] == 1


def test_broken_diagnostic_output_does_not_hide_action_result(monkeypatch):
    import src.ambit.observation_delivery as module
    class BrokenOutput:
        def write(self, value): raise OSError('diagnostic disk full')
        def flush(self): raise OSError('diagnostic disk full')
    class Metadata:
        def propose(self, **kwargs): raise OSError('receiver unavailable')
    monkeypatch.setattr(module.sys, 'stderr', BrokenOutput())
    controller = CapturedController(Metadata())
    assert controller.execute(stage=WorkflowStageV02.EXECUTE, request=b'work',
        action=lambda: 7, encode_result=lambda r: b'7') == 7
    assert controller.observation_delivery['failures'] == 2


@pytest.mark.environment_dependent
def test_live_transport_does_not_wait_for_receiver_acknowledgement(monkeypatch):
    import src.ambit.controller_capture_transport as module
    # Short socket path works on both macOS and Linux. This receiver deliberately
    # never replies. Authentication is injected only for this portable transport
    # test; native root authentication still requires platform qualification.
    monkeypatch.setattr(module, 'peer_identity', lambda sock: (1, 0, 0))
    with tempfile.TemporaryDirectory(dir='/tmp', prefix='ambit-') as directory:
        path = Path(directory) / 'receiver'
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as server:
            server.bind(str(path)); server.listen(4)
            client = ControllerCaptureClient(run_id='observation-only', socket_path=path)
            started = time.monotonic()
            client.propose(stage=WorkflowStageV02.EXECUTE, kind='begin-tool', payload=b'command')
            assert time.monotonic() - started < 1
            connection, _ = server.accept()
            with connection:
                request = json.loads(connection.recv(4096))
            assert request['schema_version'] == 'ambit.controller-capture-proposal/v0.1'
            assert client.delivery_status['locally_submitted'] == 1
            assert client.delivery_status['platform_attribution_established'] is False


def test_partial_write_is_uncertain_and_is_never_retried(monkeypatch):
    import src.ambit.controller_capture_transport as module
    attempts = []
    class PartialConnection:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def setblocking(self, enabled): assert enabled is False
        def connect(self, path): pass
        def send(self, payload):
            attempts.append(payload)
            return 1 if len(attempts) == 1 else len(payload)
    monkeypatch.setattr(module.socket, 'socket', lambda *args: PartialConnection())
    monkeypatch.setattr(module, 'peer_identity', lambda sock: (1, 0, 0))
    client = ControllerCaptureClient(run_id='observation-only', socket_path=Path('/unneeded'))
    client.propose(stage=WorkflowStageV02.EXECUTE, kind='begin-tool', payload=b'command')
    assert len(attempts) == 1
    assert client.delivery_status['dropped_or_uncertain'] == 1
    assert client.delivery_status['locally_submitted'] == 0
    client.propose(stage=WorkflowStageV02.EXECUTE, kind='end-tool', payload=b'outcome')
    assert len(attempts) == 2
    assert [json.loads(payload)['event']['sequence'] for payload in attempts] == [1, 2]
    assert client.delivery_status['dropped_or_uncertain'] == 1
    assert client.delivery_status['locally_submitted'] == 1
