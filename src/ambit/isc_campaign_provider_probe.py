"""Inject one 429 into the pinned Hermes provider route without external requests."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch


def run(root: Path, manifest_file: Path, plugin: Path) -> dict:
    manifest = json.loads(manifest_file.read_bytes())
    sys.path[:0] = [str(manifest_file.with_name("runtime.pyz")), str(Path(sys.executable).parents[2])]
    from src.ambit import workflow_agent
    from src.ambit.hermes_science_trial import _runtime_provenance
    from src.ambit.hermes_trial_binding import bind
    from src.ambit.noaa_oisst_controller import MODEL, PROVIDER
    import httpx

    if _runtime_provenance() != manifest["runtime"]:
        raise ValueError("the installed Hermes runtime differs")
    root.mkdir(mode=0o700)
    evidence = root / "journal"
    evidence.mkdir()
    home = root / "hermes"
    shutil.copytree(plugin, home / "plugins/ambit-terminal")
    config = manifest["config"]
    config["agent"].update(api_max_retries=3, auto_recovery_cycles=0)
    (home / "config.yaml").write_text(json.dumps(config))
    os.environ.update(HERMES_HOME=str(home), TERMINAL_ENV="ambit-trial", TERMINAL_CWD="/work",
                      TERMINAL_TIMEOUT="420", TERMINAL_MAX_FOREGROUND_TIMEOUT="600")
    import model_tools
    from tools import terminal_tool

    prompt = "Return only the word qualified. Use no tools."
    session = "ambit-v4-provider-offline-qualification"
    terminal = SimpleNamespace(evidence=evidence, profile=manifest["profile"], inventory={},
                               deadline=time.monotonic() + 120)
    binding = bind(terminal)
    definitions = [row for row in model_tools.get_tool_definitions(enabled_toolsets=["terminal"], quiet_mode=True)
                   if row["function"]["name"] == "terminal"]
    if definitions != manifest["resolved_tools"]:
        raise ValueError("installed Hermes changed its terminal tool definition")
    binding.schema = definitions
    plan = terminal_tool._plan_execution("ls /project", task_id=session, timeout=30, background=False, _host_local=False)
    if plan.env_type != "ambit-trial" or terminal_tool._acquire_env(plan, session) is not binding:
        raise ValueError("the existing receipt backend did not resolve")
    assignment = dict(id=session, profile=terminal.profile, inventory=terminal.inventory, prompt=prompt)
    attempts = []
    endpoint = f"https://{PROVIDER}/v1/chat/completions"

    def send(_client, request, **_kwargs):
        if request.method != "POST" or str(request.url) != endpoint:
            raise AssertionError("unexpected outgoing HTTP request in offline qualification")
        body = json.loads(request.content)
        if body.get("model") != MODEL or len(attempts) >= 2:
            raise AssertionError("the route or retry count differs")
        now = time.monotonic_ns()
        status = 200 if attempts else 429
        attempts.append(dict(monotonic_ns=now, status=status,
                             payload_sha256=hashlib.sha256(request.content).hexdigest()))
        if status == 429:
            return httpx.Response(429, request=request, headers={"Retry-After": "2"},
                                  json={"error": {"message": "synthetic rate limit", "code": "rate_limit_exceeded"}})
        if body.get("stream"):
            shared = dict(id="ambit-qualification", object="chat.completion.chunk", created=0, model=MODEL)
            chunks = [
                dict(**shared, choices=[dict(index=0, finish_reason=None, delta=dict(role="assistant", content="qualified"))]),
                dict(**shared, choices=[dict(index=0, finish_reason="stop", delta={})]),
                dict(**shared, choices=[], usage=dict(prompt_tokens=5, completion_tokens=1, total_tokens=6)),
            ]
            events = "".join(f"data: {json.dumps(chunk)}\n\n" for chunk in chunks) + "data: [DONE]\n\n"
            return httpx.Response(200, request=request, headers={"Content-Type": "text/event-stream"}, text=events)
        return httpx.Response(200, request=request, json=dict(
            id="ambit-qualification", object="chat.completion", created=0, model=MODEL,
            choices=[dict(index=0, finish_reason="stop", message=dict(role="assistant", content="qualified"))],
            usage=dict(prompt_tokens=5, completion_tokens=1, total_tokens=6)))

    with patch.object(httpx.Client, "send", send), patch.object(workflow_agent, "_key", return_value="offline-test"):
        outcome = workflow_agent.run_bound_agent(terminal, binding, definitions, assignment, prompt,
                                                system_context=workflow_agent.scoped_context())
    responses = [json.loads(path.read_bytes()) for path in evidence.glob("provider-*/response.json")]
    requests = list(evidence.glob("provider-*/request.json"))
    errors = [json.loads(path.read_bytes()) for path in evidence.glob("provider-error-*.json")]
    delay = (attempts[1]["monotonic_ns"] - attempts[0]["monotonic_ns"]) / 1e9 if len(attempts) == 2 else None
    result = dict(attempts=attempts, delay_seconds=delay, provider_requests=len(requests),
                  provider_responses=responses, provider_errors=errors, outcome=outcome,
                  config=config["agent"], endpoint=endpoint, live_provider_requests=0)
    (root / "probe.json").write_text(json.dumps(result, sort_keys=True) + "\n")
    if (delay is None or delay < 2 or len(requests) != 2 or len(responses) != 1
            or not any(row["status_code"] == 429 for row in errors)
            or not outcome["dispatch_passed"]
            or responses[0].get("assistant_message", {}).get("content") != "qualified"):
        raise ValueError("the offline Hermes 429/backoff/response qualification failed")
    return result


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))))
