from __future__ import annotations

import json

import pytest

from src.ambit import controller_launch_cli as module
from src.ambit.controller_capture import _canonical


def connection(monkeypatch: pytest.MonkeyPatch, *, server_uid: int = 0, response: object = None):
    sent = []
    class Connection:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def settimeout(self, value): pass
        def connect(self, value): pass
        def sendall(self, payload): sent.append(payload)
        def recv(self, count): return _canonical(response)
    monkeypatch.setattr(module.socket, "socket", lambda *args: Connection())
    monkeypatch.setattr(module, "peer_identity", lambda value: (99, server_uid, 123))
    return sent


def test_user_launch_client_sends_only_a_run_selector(monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    response = {"schema_version": "ambit.controller-launch-response/v0.1", "run_id": "workflow-a",
                "disposition": "running", "result": None, "full_workflow_qualified": False}
    sent = connection(monkeypatch, response=response)
    assert module.main(["start", "workflow-a", "--socket", "/run/ambit/controller/service.sock"]) == 0
    assert json.loads(sent[0]) == {"schema_version": "ambit.controller-launch-request/v0.1",
                                   "run_id": "workflow-a", "action": "start"}
    assert json.loads(capsys.readouterr().out) == response


def test_user_launch_client_refuses_untrusted_server_without_sending_selector(monkeypatch: pytest.MonkeyPatch) -> None:
    sent = connection(monkeypatch, server_uid=123)
    assert module.main(["start", "workflow-a", "--socket", "/run/ambit/controller/service.sock"]) == 65
    assert sent == []


@pytest.mark.parametrize("response", [[], {}, {"schema_version": "ambit.controller-launch-response/v0.1",
                                            "run_id": "different-run"}])
def test_user_launch_client_fails_closed_on_malformed_or_substituted_response(
    monkeypatch: pytest.MonkeyPatch, response: object,
) -> None:
    connection(monkeypatch, response=response)
    assert module.main(["status", "workflow-a", "--socket", "/run/ambit/controller/service.sock"]) == 65
