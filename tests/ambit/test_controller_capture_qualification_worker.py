from __future__ import annotations

import pytest
import json

from src.ambit.controller_capture_qualification_worker import expected_result, run_workload, phase_requests


class Capture:
    def __init__(self):
        self.events = []

    def propose(self, **event):
        self.events.append(event)


def test_network_probe_runs_inside_execute_before_declared_failure():
    actions = []
    result, code = run_workload(case='declared-failure', child_count=1, capture=Capture(),
        wait_release=lambda: actions.append('release'), spawn_child=lambda: actions.append('child'),
        network_probe=lambda: actions.append('network'))
    assert actions == ['release', 'network', 'child']
    assert code == 7 and result['declared_outcome'] == 'failed'


@pytest.mark.parametrize("case,value,returncode", [
    ("table-summary", 5, 0), ("socket-diagnostic", "health", 0), ("declared-failure", None, 7),
])
def test_distinct_workloads_share_capture_and_preserve_declared_failure(case, value, returncode):
    capture = Capture()
    spawned = []
    def release():
        assert len(capture.events) == 1
    result, code = run_workload(case=case, child_count=8, capture=capture, wait_release=release,
                                spawn_child=lambda: spawned.append(True))
    assert result == expected_result(case, 8)
    assert result["value"] == value
    assert code == returncode
    assert len(spawned) == 8
    assert [event["kind"] for event in capture.events] == ["begin-tool", "end-tool", "begin-tool", "end-tool", "terminal"]
    assert [(event["stage"].value, event["kind"], event["payload"]) for event in capture.events] == list(phase_requests(case, 8))
    assert capture.events[-1]["stage"].value == ("terminal-failure" if code else "terminal-success")


@pytest.mark.parametrize('case', ['table-summary', 'socket-diagnostic', 'declared-failure'])
@pytest.mark.parametrize('failed_attempt', [1, 2, 3, 4, 5, 'all'])
def test_unavailable_metadata_preserves_worker_actions_and_result(case, failed_attempt, capsys):
    class Unavailable:
        def __init__(self):
            self.attempts = []
        def propose(self, **kwargs):
            self.attempts.append(kwargs)
            if failed_attempt == 'all' or len(self.attempts) == failed_attempt:
                raise OSError('capture unavailable')
    capture = Unavailable()
    executed = []
    result, code = run_workload(case=case, child_count=8, capture=capture,
        wait_release=lambda: executed.append('release'), spawn_child=lambda: executed.append('child'),
        filesystem_probe=lambda: executed.append('filesystem'), network_probe=lambda: executed.append('network'))
    assert result == expected_result(case, 8)
    assert code == (7 if case == 'declared-failure' else 0)
    assert executed == ['release', 'filesystem', 'network'] + ['child'] * 8
    # Each proposal is attempted once; delivery failure cannot repeat an action.
    assert [(event['stage'].value, event['kind'], event['payload']) for event in capture.attempts] == list(phase_requests(case, 8))
    diagnostics = [json.loads(line) for line in capsys.readouterr().err.splitlines()]
    assert len(diagnostics) == 1
    assert diagnostics[0]['schema_version'] == 'ambit.controller-proposal-delivery/v0.1'
    assert diagnostics[0]['delivery']['failures'] == 1
    assert diagnostics[0]['delivery']['last_failure_type'] == 'OSError'
    assert diagnostics[0]['delivery']['platform_attribution_established'] is False


@pytest.mark.parametrize('failure_point', ['release', 'filesystem'])
def test_missing_metadata_does_not_hide_a_real_release_or_action_failure(failure_point):
    class Unavailable:
        def propose(self, **kwargs):
            raise OSError('metadata unavailable')
    executed = []
    error = RuntimeError('real workload failure')
    def release():
        executed.append('release')
        if failure_point == 'release':
            raise error
    def probe():
        executed.append('filesystem')
        raise error
    with pytest.raises(RuntimeError, match='real workload failure') as raised:
        run_workload(case='table-summary', child_count=8, capture=Unavailable(), wait_release=release,
            filesystem_probe=probe, network_probe=lambda: executed.append('network'),
            spawn_child=lambda: executed.append('child'))
    assert raised.value is error
    assert executed == (['release'] if failure_point == 'release' else ['release', 'filesystem'])


def test_filesystem_operations_are_inside_the_execute_phase_before_child_execs():
    capture = Capture()
    actions = []
    def probes():
        assert len(capture.events) == 3
        assert capture.events[-1]["kind"] == "begin-tool"
        actions.append("probes")
    run_workload(case="table-summary", child_count=1, capture=capture, wait_release=lambda: None,
                 filesystem_probe=probes, spawn_child=lambda: actions.append("child"))
    assert actions == ["probes", "child"]


def test_probe_failure_cannot_publish_a_successful_worker_oracle():
    capture = Capture()
    children = []
    def fail():
        raise OSError("probe unavailable")
    with pytest.raises(OSError, match="probe unavailable"):
        run_workload(case="declared-failure", child_count=1, capture=capture, wait_release=lambda: None,
                     filesystem_probe=fail, spawn_child=lambda: children.append(True))
    assert children == []
    assert all(event["kind"] != "terminal" for event in capture.events)


@pytest.mark.parametrize("case,count", [("other", 8), ("table-summary", 0), ("table-summary", True), ("table-summary", 33)])
def test_worker_has_a_closed_bounded_qualification_case_set(case, count):
    with pytest.raises(ValueError):
        expected_result(case, count)


@pytest.mark.parametrize("response,rejected", [
    ({"verification": "fail", "reason": "controller-capture-rejected"}, True),
    ({"verification": "pass", "receipt": {}}, False),
])
def test_peer_probe_is_a_valid_next_proposal_and_requires_explicit_rejection(monkeypatch, response, rejected):
    import src.ambit.controller_capture_qualification_worker as module
    sent = []
    class Connection:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def settimeout(self, value): pass
        def connect(self, value): pass
        def sendall(self, payload): sent.append(json.loads(payload))
    monkeypatch.setattr(module.socket, "socket", lambda *args: Connection())
    monkeypatch.setattr(module.os, "geteuid", lambda: 39200065)
    monkeypatch.setattr(module, "peer_identity", lambda connection: (123, 0, 0))
    monkeypatch.setattr(module, "receive_line", lambda connection: (json.dumps(response) + "\n").encode())
    result = module.peer_probe({"execution_uid": 39200065, "socket": "/run/fixture.sock", "run_id": "fixture"})
    assert result["rejected"] is rejected
    assert sent[0]["event"]["sequence"] == 2
    assert sent[0]["event"]["kind"] == "end-tool"
    assert "pid" not in sent[0] and "uid" not in sent[0]
