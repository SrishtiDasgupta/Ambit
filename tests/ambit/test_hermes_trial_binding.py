import json

from src.ambit.hermes_trial_binding import HermesBinding
from src.ambit.noaa_oisst_controller import MODEL


class DispatchSpy:
    def __init__(self, evidence):
        self.evidence = evidence
        self.calls = []

    def dispatch(self, call_id, command, *, timeout):
        self.calls.append((call_id, command, timeout))
        return {"exit_code": 0, "output": "OK"}


def request():
    return {"model": MODEL, "tools": [{"type": "function", "function": {"name": "terminal",
            "parameters": {"type": "object", "properties": {"command": {"type": "string"}}}}}],
            "messages": [{"role": "user", "content": "trial task"}]}


def response(model=MODEL):
    return {"model": model, "assistant_message": {"tool_calls": [{"id": "a1", "function": {
            "name": "terminal", "arguments": json.dumps({"command": "ls /project"})}}]}}


def test_hermes_only_dispatches_matching_model_call_after_retaining_schema_and_prompt(tmp_path):
    spy = DispatchSpy(tmp_path)
    binding = HermesBinding(spy)
    binding.before_request("r1", request())
    binding.after_response("r1", response())
    assert binding.execute("sbatch other", timeout=30)["returncode"] != 0
    assert binding.execute("ls /project", timeout=30)["returncode"] == 0
    assert spy.calls == [("a1", "ls /project", 30)]
    assert binding.execute("ls /project", timeout=30)["returncode"] != 0
    assert len(spy.calls) == 1
    saved = [json.loads(p.read_bytes()) for p in tmp_path.glob("provider-*/request.json")]
    assert saved == [request()]


def test_changed_model_or_additional_schema_cannot_authorize_site_work(tmp_path):
    spy = DispatchSpy(tmp_path)
    binding = HermesBinding(spy)
    binding.before_request("r1", request())
    binding.after_response("r1", response("other-model"))
    assert binding.execute("ls /project", timeout=30)["returncode"] != 0
    assert not spy.calls
    body = request()
    body["tools"].append({"type": "function", "function": {"name": "other"}})
    binding.before_request("r2", body)
    binding.after_response("r2", response())
    assert binding.execute("ls /project", timeout=30)["returncode"] != 0
    assert not spy.calls


def test_hermes_reuses_logical_request_id_before_returning_a_valid_response(tmp_path):
    spy = DispatchSpy(tmp_path)
    binding = HermesBinding(spy)
    first = request()
    second = {**first, "max_completion_tokens": 8192}
    binding.before_request("logical", first)
    binding.before_request("logical", second)
    binding.after_response("logical", response())
    assert binding.execute("ls /project", timeout=30)["returncode"] == 0
    assert binding.execute("ls /project", timeout=30)["returncode"] != 0
    assert spy.calls == [("a1", "ls /project", 30)]
    paths = list(tmp_path.glob("provider-*/request.json"))
    assert len(paths) == 2
    assert [json.loads(path.read_bytes()) for path in paths if path.with_name("response.json").exists()] == [second]
    assert [json.loads(path.read_bytes()) for path in paths if not path.with_name("response.json").exists()] == [first]


def test_hermes_cannot_reopen_request_after_it_returned_tool_proposals(tmp_path):
    spy = DispatchSpy(tmp_path)
    binding = HermesBinding(spy)
    binding.before_request("logical", request())
    binding.after_response("logical", response())
    assert binding.execute("ls /project", timeout=30)["returncode"] == 0
    binding.before_request("logical", request())
    binding.after_response("logical", response())
    assert binding.execute("ls /project", timeout=30)["returncode"] != 0
    assert spy.calls == [("a1", "ls /project", 30)]


def test_native_foreground_receives_site_failure_in_its_returncode_field(tmp_path):
    spy = DispatchSpy(tmp_path)
    spy.dispatch = lambda *args, **kw: {"exit_code": 1, "output": "cp: No such file or directory"}
    binding = HermesBinding(spy)
    binding.before_request("r1", request())
    binding.after_response("r1", response())
    result = binding.execute("ls /project")
    assert result["returncode"] == 1 and result["output"] == "cp: No such file or directory"


def test_ambiguous_proposals_record_backend_attempts_without_site_dispatch(tmp_path):
    spy = DispatchSpy(tmp_path)
    binding = HermesBinding(spy)
    binding.before_request("r1", request())
    reply = response()
    calls = reply["assistant_message"]["tool_calls"]
    calls.append({**calls[0], "id": "a2"})
    binding.after_response("r1", reply)
    for _ in calls:
        assert binding.execute("ls /project", timeout=30)["returncode"] != 0
    attempts = [json.loads(p.read_bytes()) for p in tmp_path.glob("backend-*.json")]
    assert len(attempts) == 2 and not spy.calls
    assert all(a["candidates"] == ["a1", "a2"] and a["call_id"] is None for a in attempts)


def test_pinned_hermes_post_api_hook_delivers_flat_function_fields(tmp_path):
    spy = DispatchSpy(tmp_path)
    binding = HermesBinding(spy)
    binding.before_request("r1", request())
    reply = response()
    call = reply["assistant_message"]["tool_calls"][0]
    call.update(call.pop("function"), provider_data=None)
    binding.after_response("r1", reply)
    assert binding.guard("terminal", {"command":"ls /project"}) is None
    assert binding.execute("ls /project", timeout=120)["returncode"] == 0
    assert spy.calls == [("a1", "ls /project", 120)]
    mixed = {**call, "function":{"name":"terminal","arguments":'{"command":"sbatch other"}'}}
    reply["assistant_message"]["tool_calls"] = [mixed]
    binding.before_request("r2", request())
    binding.after_response("r2", reply)
    assert binding.execute("sbatch other", timeout=120)["returncode"] != 0
