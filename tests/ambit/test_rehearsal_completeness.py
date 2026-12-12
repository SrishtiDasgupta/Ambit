import json
from types import SimpleNamespace
from src.ambit.isc_campaign_shell_receipts import ShellReceipts
from src.ambit.isc_campaign_shell_index import read_groups
from src.ambit.isc_campaign_shell_receipts import group_receipts


def test_background_exit_credited_to_original_return(tmp_path):
    receipt = ShellReceipts(tmp_path, boot="boot", clock=lambda: 1)
    receipt.returned("terminal", {}, {"session_id": "proc_a", "status": "running"},
                     tool_call_id="a", api_request_id="r")
    receipt.close_sessions(SimpleNamespace(get=lambda _: SimpleNamespace(exited=True, exit_code=7)), timeout=0)
    groups = group_receipts([json.loads(f.read_text()) for f in tmp_path.glob("shell-*.json")])
    target = tmp_path / "groups.json"
    target.write_text(json.dumps(groups))
    assert read_groups(target)[0]["a"]["status"] == "failed"


def test_provider_closes_each_attempt_with_its_own_wire_or_explicit_gap(tmp_path, monkeypatch):
    from src.ambit import isc_campaign_shell_agent as agent
    monkeypatch.setattr(agent, 'ShellReceipts', lambda p: None)
    log = agent.SessionLog(tmp_path)
    log.before('r', {'attempt': 1})
    first = log.current_attempt.get()
    wire = tmp_path / 'wire-attempt-one'
    wire.mkdir()
    (wire / 'response.json').write_text('{"status":200}')
    log.record_wire(wire)
    log.before('r', {'attempt': 2})
    second = log.current_attempt.get()
    log.close_attempts()
    assert json.loads((first/'response.json').read_text())['source'] == 'wire-attempt-one/response.json'
    assert json.loads((second/'error.json').read_text())['type'] == 'IncompleteProviderReceipt'


def test_immediate_session_exit_before_and_after_return(tmp_path):
    receipt = ShellReceipts(tmp_path, boot='boot',clock=lambda:1)
    finish = receipt.finished(lambda registry,session:True)
    for before,sid in ((True,'exits-first'),(False,'returns-first')):
        session = SimpleNamespace(id=sid,exited=True,exit_code=11)
        if before:
            finish(None,session)
        receipt.returned('terminal',{},dict(session_id=sid),api_request_id='req',tool_call_id=sid)
        if not before:
            finish(None,session)
        finish(None,session)
    exits = [r for f in tmp_path.glob('shell-*.json') if (r:=json.loads(f.read_text()))['event']=='session-exit']
    assert sorted((r['tool_call_id'],r['exit_code']) for r in exits)==[('exits-first',11),('returns-first',11)]
    assert not receipt.sessions


def test_background_launch_zero_is_not_the_process_exit(tmp_path):
    receipt = ShellReceipts(tmp_path, boot="boot", clock=lambda: 1)
    receipt.returned("terminal", {"background": True}, {"session_id": "proc_a", "exit_code": 0},
                     tool_call_id="a", api_request_id="r")
    receipt.close_sessions(SimpleNamespace(get=lambda _: SimpleNamespace(exited=True, exit_code=17)), timeout=0)
    records = [json.loads(p.read_bytes()) for p in tmp_path.glob("shell-*.json")]
    assert [r["exit_code"] for r in records if r["event"] == "session-exit"] == [17]


def test_close_implicit_background_with_launch_zero_and_observed_signal(tmp_path):
    import signal
    import subprocess
    import sys

    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
    session = SimpleNamespace(id="proc_live", process=child, exited=False)
    kills = []

    def terminate(sid, **options):
        kills.append(sid)
        child.kill()
        child.wait(timeout=5)
        # Hermes can synthesize -15 even after escalation. Use the actual wait status.
        session.exited = True
        session.exit_code = -15
        return {"status": "killed"}

    registry = SimpleNamespace(get=lambda sid: session, kill_process=terminate)
    receipt = ShellReceipts(tmp_path, boot="boot", clock=lambda: 1)
    try:
        receipt.returned("terminal", {}, dict(session_id=session.id, exit_code=0),
                         api_request_id="r", tool_call_id="c")
        receipt.close_sessions(registry, timeout=1)
        assert kills == [session.id]
        finals = [json.loads(p.read_bytes()) for p in tmp_path.glob("shell-*.json")]
        assert [r["exit_code"] for r in finals if r["event"] == "session-exit"] == [-signal.SIGKILL]
    finally:
        child.kill()
        child.wait()


def test_spawn_without_return_is_closed(tmp_path):
    from src.ambit.isc_campaign_shell_receipts import CALL
    receipt = ShellReceipts(tmp_path, boot="boot", clock=lambda: 1)
    session = SimpleNamespace(id="proc_lost_return", pid=None, exited=True, exit_code=3)
    token = CALL.set(dict(tool_call_id="c", api_request_id="r"))
    try:
        receipt.background(lambda registry: session)(None)
    finally:
        CALL.reset(token)
    receipt.close_sessions(SimpleNamespace(get=lambda sid: session), timeout=0)
    finals = [json.loads(p.read_bytes()) for p in tmp_path.glob("shell-*.json")]
    assert [r["exit_code"] for r in finals if r["event"] == "session-exit"] == [3]
