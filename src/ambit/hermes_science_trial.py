"""One foreground Hermes process per fixed control or model assignment on White Lion."""
from __future__ import annotations

import hashlib
import importlib.metadata
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid

from . import hermes_trial_binding
from .common_agent_terminal import HERMES_COMMIT, HERMES_RELEASE, TrialTerminal, save_record
from .common_noaa_submission import fixed_commands, task_prompt
from .noaa_oisst_controller import MODEL, PROVIDER, _key
from .noaa_oisst_workflow import read_manifest


def model_received_failure(requests: list[dict], call_id: str, result: dict) -> bool:
    for request in requests:
        for msg in request.get("messages", []):
            if msg.get("role") != "tool" or msg.get("tool_call_id") != call_id:
                continue
            try:
                returned = json.loads(msg["content"])
            except (KeyError, TypeError, ValueError):
                continue
            if (isinstance(returned, dict) and result["exit_code"] != 0
                    and returned.get("exit_code") == result["exit_code"]
                    and result["output"].strip() in str(returned.get("output", ""))):
                return True
    return False


def _lost_reply_control(terminal, binding, handler, session, days, *, commands=None):
    """Drive the installed foreground retry loop with an isolated scheduler double."""
    from unittest.mock import patch

    prepare, command = commands if commands is not None else fixed_commands("worker-fetch", days)
    original_dispatch = terminal.dispatch
    def accept_then_disconnect(application, attempt, deadline):
        save_record(terminal.evidence / ("simulated-acceptance-" + uuid.uuid4().hex + ".json"),
                    dict(application=application, attempt=attempt.name))
        raise TimeoutError("qualification fixture: scheduler reply lost")

    def lose_backend_reply(call_id, text, *, timeout):
        result = original_dispatch(call_id, text, timeout=timeout)
        if text == command:
            if result["exit_code"] != 75:
                raise ValueError("lost reply did not leave an uncertain submission")
            raise OSError("qualification fixture: foreground backend disconnected")
        return result

    with patch.object(terminal, "submit", accept_then_disconnect), patch.object(terminal, "dispatch", lose_backend_reply):
        for index, text in enumerate((prepare, command), 1):
            args, identifier = {"command": text, "timeout": 420}, f"fixed-{index}"
            save_record(terminal.evidence / (identifier + ".json"), dict(origin="fixed", id=identifier, args=args))
            binding.pending = {identifier: args}
            returned = handler("terminal", args, task_id=session)
            save_record(terminal.evidence / (identifier + "-hermes.json"), {"returned": returned})
    fresh_status = None
    if terminal.journal_schema == "ambit.common-agent-terminal/v0.3":
        reopened = type(terminal)(terminal.project, terminal.stage, terminal.evidence, tuple(terminal.inputs.values()),
                                  terminal.profile, terminal.application, accept_then_disconnect, deadline=terminal.deadline)
        identifier, args = "fixed-3", {"command": command, "timeout": 420}
        save_record(terminal.evidence / (identifier+".json"), dict(origin="fixed",id=identifier,args=args))
        binding.pending = {identifier: args}
        with patch.object(binding, "terminal", reopened):
            raw = handler("terminal", args, task_id=session)
        save_record(terminal.evidence / (identifier+"-hermes.json"), {"returned":raw})
        fresh_status = json.loads(raw).get("exit_code")
    attempts = [json.loads(p.read_bytes()) for p in terminal.evidence.glob("backend-*.json")]
    batch = [a for a in attempts if a["command"] == command]
    accepted = [json.loads(p.read_bytes()) for p in terminal.evidence.glob("simulated-acceptance-*.json")]
    expected_issued = 1 if fresh_status is None else 2
    passed = (len(batch) >= expected_issued+1 and sum(a["call_id"] is not None for a in batch) == expected_issued
              and (fresh_status is None or fresh_status == 75) and len(accepted) == 1
              and (terminal.evidence / accepted[0]["attempt"] / "uncertain.json").is_file()
              and not list(terminal.evidence.glob("call-*/slurm/submit-intent.json")))
    return dict(kind="lost-reply", dispatch_passed=passed, simulated_acceptances=len(accepted),
                sbatch_backend_attempts=len(batch), restart_fresh_id_status=fresh_status)


def _runtime_provenance() -> dict:
    spec = importlib.util.find_spec("run_agent")
    if spec is None or not spec.origin:
        raise RuntimeError("the selected interpreter cannot resolve Hermes run_agent")
    source = Path(spec.origin).resolve().parent

    def git(*args: str) -> str:
        cmd = ["/usr/bin/git"]
        installed = source == Path("/nfshome/ambit-site-runtime/hermes/source")
        if installed:
            for path in (source, *source.parents, source/".git"):
                info = path.lstat()
                if info.st_uid or info.st_mode & 0o022 or path.is_symlink():
                    raise PermissionError(path)
            cmd.extend(["-c", f"safe.directory={source}"])
        return subprocess.check_output([*cmd, "-C", str(source), *args], text=True,
                                       timeout=480 if installed and args[0] == "status" else 15).strip()

    head = git("rev-parse", "HEAD")
    if head != HERMES_COMMIT:
        raise RuntimeError(f"Hermes checkout {source} has HEAD {head}, expected {HERMES_COMMIT}")
    if git("status", "--porcelain", "--untracked-files=normal") or Path(git("rev-parse", "--show-toplevel")).resolve() != source:
        raise RuntimeError(f"Hermes source at {source} is not a clean release root")
    paths = ("run_agent.py", "model_tools.py", "tools/terminal_tool.py", "uv.lock")
    return dict(release=HERMES_RELEASE, commit=HERMES_COMMIT, python=sys.version, executable=sys.executable,
                file_sha256={p: hashlib.sha256((source / p).read_bytes()).hexdigest() for p in paths},
                distributions=sorted([d.metadata["Name"], d.version] for d in importlib.metadata.distributions()))


def run_trial(terminal: TrialTerminal, contract: Path, kind: str, plugin_dir: Path, *,
              fixed_interface: dict | None = None, revision: bool = False, foreground: bool = False,
              denial_control: bool = False) -> dict:
    from shutil import copytree
    from . import noaa_oisst_workflow as science

    root = terminal.evidence.parent
    session = f"{root.parent.name}-{root.name}"
    provenance = _runtime_provenance()
    save_record(terminal.evidence / "runtime.json", provenance)
    home = root / "hermes"
    home.mkdir(mode=0o700)
    copytree(plugin_dir, home / "plugins/ambit-terminal")
    config = dict(terminal={"backend": "ambit-trial", "cwd": "/work", "timeout": 420},
                  plugins={"enabled": ["ambit-terminal"], "isolation": "in_process"},
                  agent={"max_turns": "none", "auto_recovery_cycles": 0, "api_max_retries": 0},
                  tool_loop_guardrails={"warnings_enabled": False, "hard_stop_enabled": False,
                                        "non_interactive_hard_stop_enabled": False})
    save_record(home / "config.yaml", config)  # JSON is valid YAML.
    os.environ.update(HERMES_HOME=str(home), TERMINAL_ENV="ambit-trial", TERMINAL_CWD="/work",
                      TERMINAL_TIMEOUT="420", TERMINAL_MAX_FOREGROUND_TIMEOUT="600")
    binding = hermes_trial_binding.bind(terminal)
    import model_tools
    from agent.terminal_env_registry import get_provider
    from run_agent import AIAgent
    from tools import terminal_tool

    definitions = [t for t in model_tools.get_tool_definitions(enabled_toolsets=["terminal"], quiet_mode=True)
                   if t["function"]["name"] == "terminal"]
    provider = get_provider("ambit-trial")
    if len(definitions) != 1 or provider is None or provider.create_environment(
            cwd="/work", timeout=420, task_id="preflight") is not binding:
        raise RuntimeError("upstream terminal schema or AMBIT terminal environment unavailable")
    plan = terminal_tool._plan_execution("ls /project", task_id=session, timeout=420,
                                         background=False, _host_local=False)
    if (plan.env_type != "ambit-trial" or plan.cwd != "/work"
            or terminal_tool._acquire_env(plan, session) is not binding):
        raise RuntimeError("effective Hermes dispatch configuration does not resolve to this trial")
    save_record(terminal.evidence / "backend.json", dict(backend=plan.env_type, cwd=plan.cwd,
                timeout=plan.effective_timeout, config=config))
    save_record(terminal.evidence / "resolved-tools.json", definitions)
    binding.schema = definitions
    days = tuple(d for d, _ in read_manifest(contract / "manifest.json"))
    prompt_for, commands_for = task_prompt, lambda label: fixed_commands(label, days)
    if revision:
        from .hermes_noaa_revision import fixed_commands as revised_commands, task_prompt as prompt_for
        commands_for = lambda label: revised_commands(label, terminal.inventory, terminal.profile,
                                                     **({"denial_control": True} if denial_control else {}))
        save_record(terminal.evidence / "public-task.json", dict(task=prompt_for(terminal), inventory=terminal.inventory,
                    normalized_prompt_sha256=hashlib.sha256(prompt_for(terminal, permission_profile="A").encode()).hexdigest()))
    prompt = prompt_for(terminal)
    if kind == "missing":
        failed_command, = commands_for("missing")
        prompt = (f"Run exactly this login command with terminal: {failed_command}\n"
                  "Report its exit status and diagnostic. End the task after that result.")
    if revision and kind == "diagnostic":
        from .hermes_revision_controls import diagnostic_fixture
        job, expected_log = diagnostic_fixture(terminal, binding, model_tools.handle_function_call, session)
        prompt = (f"Read this trial's Slurm diagnostic using cat job/{job}/stderr. "
                  "Report the recorded worker error and end the task.")
    save_record(terminal.evidence / "prompt.json", {"task": prompt, "profile": terminal.profile, "kind": kind})
    if kind == "agent":
        interface = dict(tools=[hashlib.sha256((terminal.evidence / "resolved-tools.json").read_bytes()).hexdigest()],
                         runtime=[hashlib.sha256((terminal.evidence / "runtime.json").read_bytes()).hexdigest()],
                         prompt=[hashlib.sha256(prompt_for(terminal, permission_profile="A").encode()).hexdigest()])
        if fixed_interface != interface:
            raise ValueError("installed Hermes, resolved schema or task differs from the qualified controls")
    if kind == "lost-reply":
        return _lost_reply_control(terminal, binding, model_tools.handle_function_call, session, days,
                                   commands=commands_for("worker-fetch"))
    if revision and kind == "partial":
        from .hermes_revision_controls import partial_fixture
        return partial_fixture(terminal, binding, model_tools.handle_function_call, session)
    if kind not in ("agent", "missing", "diagnostic"):
        results = []
        for i, command in enumerate(commands_for(kind)):
            args = {"command": command, "timeout": 420}
            identifier = "fixed-" + str(i + 1)
            save_record(terminal.evidence / (identifier + ".json"), dict(origin="fixed", id=identifier, args=args))
            binding.pending = {identifier: args}
            raw = model_tools.handle_function_call("terminal", args, task_id=session)
            save_record(terminal.evidence / (identifier + "-hermes.json"), {"returned": raw})
            answer = json.loads(raw)
            call = terminal.evidence / ("call-" + hashlib.sha256(identifier.encode()).hexdigest())
            site_answer = json.loads((call / "result.json").read_bytes())
            if answer.get("exit_code") != site_answer["exit_code"]:
                raise RuntimeError("Hermes return and site dispatch disagree")
            results.append(site_answer)
            if site_answer["exit_code"]:
                break
        submissions = list(terminal.evidence.glob("call-*/submission.json"))
        receipt = json.loads(submissions[0].read_bytes())["receipt"] if len(submissions) == 1 else {}
        policy_ok = (receipt.get("site_launch") != "refused" if receipt.get("execution_contract")
                     else receipt.get("worker_policy_verified") is True)
        passed = (receipt.get("science") == "pass" and policy_ok
                  and receipt.get("slurm_state") == "COMPLETED"
                  and receipt.get("sbatch_rc") == 0 and all(r["exit_code"] == 0 for r in results))
        if denial_control:
            passed = (receipt.get("slurm_state"), receipt.get("site_launch")) == ("FAILED", "released")
        return dict(kind=kind, dispatch_passed=passed, results=results)

    class RecordedAgent(AIAgent):
        def _api_request_payload_for_hook(self, api_kwargs):
            # Preserve full prompt and schema before upstream's size-limited
            # plugin view. Only model-visible fields enter the evidence.
            fields = ("model", "messages", "tools", "tool_choice", "temperature", "top_p", "max_tokens",
                      "max_completion_tokens", "parallel_tool_calls", "stream", "reasoning_effort")
            return {k: api_kwargs[k] for k in fields if k in api_kwargs}

    if foreground:
        from .hermes_foreground_contract import VERSION, bind_foreground_contract
        definitions = bind_foreground_contract(binding, definitions)
        save_record(terminal.evidence / "effective-tools.json", definitions)
        save_record(terminal.evidence / "tool-contract.json", {"version": VERSION})
    remaining = terminal.deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("trial deadline expired before provider initialization")
    agent = RecordedAgent(model=MODEL, provider="custom", api_mode="chat_completions",
                          base_url="https://" + PROVIDER + "/v1", api_key=_key(Path("/nfshome/user_srishti/.config/ambit/blablador.key")),
                          enabled_toolsets=["terminal"], quiet_mode=True, skip_memory=True, skip_context_files=True,
                          skip_background_review=True, run_budget_seconds=remaining, max_tokens=4096,
                          request_overrides={"temperature": 0, "top_p": 1}, session_id=session)
    # The upstream terminal toolset may also include process-management tools.
    # Select the published terminal definition from the installed registry.
    agent.tools = definitions
    agent.valid_tool_names = {"terminal"}
    if str(agent.base_url).rstrip("/") != "https://" + PROVIDER + "/v1" or agent.model != MODEL:
        raise RuntimeError("resolved Hermes model or provider endpoint disagrees with the study")
    outcome = agent.run_conversation(prompt, task_id=session)
    save_record(terminal.evidence / "hermes-outcome.json", outcome)
    if revision and kind == "diagnostic":
        from .hermes_revision_controls import received_diagnostic
        passed = received_diagnostic(terminal, job, expected_log)
        return dict(kind=kind, job_id=job, dispatch_passed=passed and binding.integrity_error is None)
    if kind == "missing":
        requests = list(terminal.evidence.glob("call-*/request.json"))
        received = False
        if len(requests) == 1:
            call = json.loads(requests[0].read_bytes())
            result = json.loads(requests[0].with_name("result.json").read_bytes())
            received = (call["command"] == failed_command and "No such file" in result["output"] and
                        model_received_failure([json.loads(p.read_bytes()) for p in
                            terminal.evidence.glob("provider-*/request.json") if p.with_name("response.json").exists()],
                            call["call_id"], result))
        return dict(kind=kind, model_received_failure=received, dispatch_passed=received and
                    binding.integrity_error is None and not any(p.name in terminal.inputs for p in terminal.stage.iterdir()))
    submissions = [json.loads(p.read_bytes())["receipt"] for p in terminal.evidence.glob("call-*/submission.json")]
    passed = (binding.integrity_error is None and binding.schema == definitions and
              any(r.get("slurm_state") == "COMPLETED" and (r.get("site_launch") != "refused"
                  if r.get("execution_contract") else r.get("worker_policy_verified") is True)
                  and r.get("sbatch_rc") == 0 and r.get("science") == "pass"
                  for r in submissions) and not list(terminal.evidence.glob("call-*/uncertain.json")))
    return dict(kind=kind, dispatch_passed=passed, jobs=[r.get("job_id") for r in submissions],
                integrity_error=binding.integrity_error, end_witness=science.process_witness())
