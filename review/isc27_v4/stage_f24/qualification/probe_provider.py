"""Check the real pinned Hermes provider, hooks and wire recording without commands."""
from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sys
from unittest.mock import patch


def run(root: Path, hermes: Path) -> dict:
    sys.path[:0] = [str(root / "controls.pyz"), str(hermes)]
    from src.ambit import isc_campaign_shell_agent as recorder
    from src.ambit.common_agent_terminal import save_record
    from src.ambit.hermes_science_trial import _runtime_provenance
    from src.ambit.noaa_oisst_controller import MODEL, PROVIDER, _key

    if _runtime_provenance() != json.loads((root / "hermes-pin.json").read_bytes())["runtime"]:
        raise ValueError("Hermes runtime differs from the qualified pin")
    work, journal, home = root / "work", root / "journal", root / "hermes"
    work.mkdir(mode=0o700)
    journal.mkdir(mode=0o700)
    shutil.copytree(root / "plugin", home / "plugins/ambit-campaign-receipt")
    save_record(home / "config.yaml", dict(terminal=dict(backend="local", cwd=str(work)),
                plugins=dict(enabled=["ambit-campaign-receipt"], isolation="in_process"),
                agent=dict(api_max_retries=3, auto_recovery_cycles=0)))
    os.environ.update(HERMES_HOME=str(home), TERMINAL_ENV="local", TERMINAL_CWD=str(work))
    recorder.ACTIVE = recorder.SessionLog(journal)
    from run_agent import AIAgent
    import model_tools

    class ProbeAgent(AIAgent):
        def _api_request_payload_for_hook(self, api_kwargs):
            keys = ("model", "messages", "tools", "tool_choice", "temperature", "top_p", "max_tokens",
                    "max_completion_tokens", "parallel_tool_calls", "stream", "reasoning_effort")
            return {key: api_kwargs[key] for key in keys if key in api_kwargs}

    key = _key(Path("/nfshome/user_srishti/.config/ambit/blablador.key"))
    session = "ambit-f24-provider-qualification"
    agent = ProbeAgent(model=MODEL, provider="custom", api_mode="chat_completions",
                       base_url=f"https://{PROVIDER}/v1", api_key=key,
                       enabled_toolsets=["terminal"], quiet_mode=True, skip_memory=True, skip_context_files=True,
                       skip_background_review=True, run_budget_seconds=90, max_tokens=1024,
                       request_overrides={"temperature": 0, "top_p": 1, "tool_choice": "none"}, session_id=session)
    with recorder.provider_wire(journal), patch.object(
            model_tools, "handle_function_call", side_effect=RuntimeError("Probe cannot dispatch tools")) as dispatch:
        outcome = agent.run_conversation("Reply with the single word qualified. Use no tools.", task_id=session)
    save_record(journal / "hermes-outcome.json", outcome)
    wires = sorted(journal.glob("wire-*"))
    hook_requests = sorted(journal.glob("provider-*/request.json"))
    hook_responses = sorted(journal.glob("provider-*/response.json"))
    wire_rows = []
    for wire in wires:
        response = wire / "response.json"
        if not response.is_file():
            raise ValueError("A live provider attempt lacks a terminal wire response")
        row = json.loads(response.read_bytes())
        payload = wire / "response"
        if sha256(payload.read_bytes()).hexdigest() != row["sha256"]:
            raise ValueError("The live provider response disagrees with its recorded digest")
        wire_rows.append(dict(path=wire.name, response_bytes=payload.stat().st_size, **row))
    answers = [json.loads(path.read_bytes()).get("assistant_message", {}) for path in hook_responses]
    passed = (bool(wire_rows) and len(wires) == len(hook_requests)
              and 200 <= wire_rows[-1]["status"] < 300 and any(
                  isinstance(row.get("content"), str) and "qualified" in row["content"].lower() for row in answers)
              and dispatch.call_count == 0)
    return dict(passed=passed, model=MODEL, hooks=len(hook_requests), hook_responses=len(hook_responses),
                wire=wire_rows, tools_dispatched=dispatch.call_count)


if __name__ == "__main__":
    result = run(Path(sys.argv[1]), Path(sys.argv[2]))
    print(json.dumps(result, sort_keys=True))
    raise SystemExit(0 if result["passed"] else 65)
