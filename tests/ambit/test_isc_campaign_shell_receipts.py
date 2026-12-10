import json
from types import SimpleNamespace
from concurrent.futures import ThreadPoolExecutor

from src.ambit.isc_campaign_shell_receipts import ShellReceipts, group_receipts


def test_standard_terminal_inputs_results_and_overlapping_calls_are_preserved(tmp_path):
    class Environment:
        def _run_bash(self, command, **options):
            return SimpleNamespace(pid=None, args=["bash", "-c", command])

    class Registry:
        def spawn_local(self, command, **options):
            return SimpleNamespace(pid=None, process=SimpleNamespace(args=["sh", "-c", command]))

    def dispatch(name, arguments, **options):
        if arguments.get("background"):
            Registry().spawn_local(arguments["command"])
        else:
            Environment()._run_bash(arguments["command"])
        result = {"exit_code": 124 if arguments.get("timeout") else 0}
        receipt.returned(name, arguments, result, **options)
        return result

    receipt = ShellReceipts(tmp_path, boot="boot", clock=lambda: 1)
    tools = SimpleNamespace(handle_function_call=dispatch)
    with receipt.instrument(tools, Environment, Registry):
        with ThreadPoolExecutor(max_workers=2) as threads:
            futures = [threads.submit(tools.handle_function_call, "terminal", args, api_request_id="r",
                                      tool_call_id=identity) for identity, args in (
                ("one", {"command": "ls | cat", "timeout": 1}),
                ("two", {"command": "sleep 1 &", "background": True}))]
            assert [future.result()["exit_code"] for future in futures] == [124, 0]
    assert tools.handle_function_call is dispatch
    records = [json.loads(path.read_text()) for path in tmp_path.glob("shell-*.json")]
    foreground, background = group_receipts(records)
    assert foreground["executors"][0]["argv"] == ["bash", "-c", "ls | cat"]
    assert background["executors"][0]["argv"] == ["sh", "-c", "sleep 1 &"]


def test_pre_dispatch_refusal_and_unswallowed_exception(tmp_path):
    from pytest import raises

    receipt = ShellReceipts(tmp_path, boot="boot", clock=lambda: 1)
    receipt.returned("terminal", {"command": "sleep 10"}, {"error": "refused"},
                     api_request_id="r", tool_call_id="refused", status="blocked")

    def fail(*args, **kwargs):
        raise RuntimeError("native failure")

    with raises(RuntimeError, match="native failure"):
        receipt.dispatch(fail)("terminal", {}, api_request_id="r", tool_call_id="error")
    records = [json.loads(path.read_text()) for path in tmp_path.glob("shell-*.json")]
    error, refused = group_receipts(records)
    assert error["status"] == "missing_return"
    assert refused["status"] == "recorded" and not refused["executors"]


def test_operator_uid_is_only_for_scripted_qualification(tmp_path):
    import os
    from pytest import raises
    from src.ambit.isc_campaign_shell_agent import verify_account

    uid = os.getuid()
    policy = dict(shell_uid=uid, operator_uid=uid, project=str(tmp_path), checks={})
    with raises(ValueError, match="attested workload identity"):
        verify_account(tmp_path, policy, uid)


def test_failed_storage_does_not_change_terminal_return(tmp_path, monkeypatch, capsys):
    receipts = ShellReceipts(tmp_path, boot="boot", clock=lambda: 1)

    def fail(*args, **kwargs):
        raise OSError("no space")

    monkeypatch.setattr(receipts, "emit", fail)
    obj = {"exit_code": 0}
    assert receipts.dispatch(lambda *args, **kwargs: obj)("terminal", {"command": "true"},
                                                         api_request_id="r", tool_call_id="t") is obj
    assert "no space" in capsys.readouterr().err
