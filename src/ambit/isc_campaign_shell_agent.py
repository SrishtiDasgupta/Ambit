"""Prepare the standard Hermes terminal for a policy-attested campaign account."""
from __future__ import annotations

from contextvars import ContextVar
from uuid import uuid4
import json
import os
from pathlib import Path
import shutil
import stat
import time

from .common_agent_terminal import save_record
from .hermes_science_trial import _runtime_provenance
from .isc_campaign_trial_profile import PROVIDER_MAX_ATTEMPTS
from .isc_campaign_shell_receipts import ShellReceipts, group_receipts
from .isc_campaign_v4_launcher import provider_wire
from .isc_campaign_v4_recipes import digest
from hashlib import sha256
from .noaa_oisst_controller import MODEL, PROVIDER

ACTIVE = None


def verify_account(work: Path, policy: dict, uid: int) -> None:
    """Check the operator's attestation and the actual dedicated shell identity."""
    required = ("no_sudo", "shared_storage_reserve", "limited_slurm_partition", "slurm_walltime", "proxy_only_egress")
    if uid == 0 or uid == policy.get("operator_uid") or uid != policy.get("shell_uid"):
        raise ValueError("The campaign shell requires the independently attested workload identity")
    if work.resolve() != Path(policy["project"]).resolve() or work.stat().st_uid != uid:
        raise ValueError("Campaign project identity differs from site policy")
    site = policy.get("checks", {})
    if any(not isinstance(site.get(key), dict) or site[key].get("verified") is not True
           or not site[key].get("evidence") for key in required):
        raise ValueError("Campaign site-policy evidence is incomplete")


class SessionLog:
    def __init__(self, path: Path):
        self.path = path
        self.receipts = ShellReceipts(path)
        self.attempts = {}
        self.current_attempt = ContextVar("provider_attempt", default=None)

    def before(self, api_request_id: str, request: dict, **fields: object) -> None:
        attempts = self.attempts.setdefault(api_request_id, [])
        directory = self.path / ("provider-" + uuid4().hex)
        directory.mkdir(mode=0o700)
        attempts.append(directory)
        self.current_attempt.set(directory)
        save_record(directory/"identity.json", dict(api_request_id=api_request_id,
                    route={key: fields.get(key) for key in ("base_url", "provider", "api_mode", "session_id", "turn_id")}))
        save_record(directory/"request.json", request)

    def record_wire(self, folder: Path) -> None:
        attempt = self.current_attempt.get()
        if attempt:
            save_record(attempt / (folder.name + ".json"), {"folder": folder.name})

    def close_attempts(self) -> None:
        for attempts in self.attempts.values():
            for attempt in attempts:
                if any((attempt/name).exists() for name in ("response.json", "error.json")):
                    continue
                terminals = []
                for link in sorted(attempt.glob("wire-*.json")):
                    folder = self.path / json.loads(link.read_bytes())["folder"]
                    for kind in ("response", "error"):
                        if (folder/(kind+".json")).is_file():
                            terminals.append((kind, folder.name))
                if len(terminals) == 1:
                    kind, folder = terminals[0]
                    save_record(attempt/(kind+".json"), {"source": folder+"/"+kind+".json"})
                else:
                    save_record(attempt/"error.json", {"type": "IncompleteProviderReceipt",
                                "observed_wire_terminals": terminals})

    def after(self, api_request_id: str, response: dict, **fields: object) -> None:
        attempts = self.attempts.get(api_request_id, [])
        attempt = self.current_attempt.get()
        if attempt in attempts:
            save_record(attempt/"response.json", response)
        else:
            self.receipts.event("provider-response-without-request", api_request_id=api_request_id, response=response)

    def provider_error(self, **fields: object) -> None:
        record = {key: fields.get(key) for key in
                  ("api_request_id", "status_code", "retry_count", "error", "reason")}
        self.receipts.event("provider-error", **record)
        attempts = self.attempts.get(record["api_request_id"], [])
        attempt = self.current_attempt.get()
        if attempt in attempts:
            save_record(attempt / f"error-{time.monotonic_ns()}.json", record)
            if not (attempt / "error.json").exists():
                save_record(attempt / "error.json", record)


def run(work: Path, evidence: Path, policy_file: Path, freeze_path: Path, approval_sha256: str,
        task: str, runtime: dict, plugin: Path, *, provider_fd: int | None, assignment: str) -> None:
    """Prepare a fresh run following explicit approval of the site-qualified freeze."""
    global ACTIVE
    freeze = json.loads(freeze_path.read_bytes())
    policy = json.loads(policy_file.read_bytes())
    metadata = policy_file.stat()
    if (metadata.st_uid != 0 or metadata.st_mode & (stat.S_IWGRP | stat.S_IWOTH)
            or digest(policy_file) != freeze.get("site_policy_sha256")):
        raise ValueError("Campaign policy attestation is outside operator custody")
    if (digest(freeze_path) != approval_sha256 or freeze.get("launch_authorized") is not True
            or _runtime_provenance() != runtime):
        raise ValueError("Campaign launcher or runtime approval is missing")
    if sha256(task.encode()).hexdigest() != freeze.get("task_sha256", {}).get(assignment):
        raise ValueError("The campaign task differs from the frozen assignment")
    verify_account(work, policy, os.getuid())
    option_b = freeze.get("cohort") == "option-b"
    provider_socket = None
    base_url = f"https://{PROVIDER}/v1"
    if option_b:
        from .isc_campaign_pinned_plugin import install_discovery, verify_hooks
        from .isc_campaign_provider_proxy import ENV_SOCKET, LOCAL_BASE
        if provider_fd is not None:
            raise ValueError("Option B credentials belong to the supervisor")
        provider_socket = os.environ.pop(ENV_SOCKET)
        base_url = LOCAL_BASE
        key = "local-proxy"  # SDK placeholder, never transmitted.
    else:
        with os.fdopen(provider_fd, "r", encoding="utf-8") as source:
            key = source.read().strip()
        if not key:
            raise ValueError("Missing provider credential")
    evidence.mkdir(mode=0o700)
    home, journal = evidence/"hermes", evidence/"journal"
    journal.mkdir(mode=0o700)
    if option_b:
        home.mkdir(mode=0o700)
    else:
        shutil.copytree(plugin, home / "plugins/ambit-campaign-receipt")
    provider_attempts = PROVIDER_MAX_ATTEMPTS if option_b else 3
    save_record(home/"config.yaml", dict(terminal=dict(backend="local", cwd=str(work)),
                plugins=dict(enabled=["ambit-campaign-receipt"], isolation="in_process"),
                agent=dict(api_max_retries=provider_attempts, auto_recovery_cycles=0, max_turns="none")))
    os.environ.update(HERMES_HOME=str(home), TERMINAL_ENV="local", TERMINAL_CWD=str(work))
    proxy = "http://127.0.0.1:18381"
    bypass = f"{os.environ.get('NO_PROXY') or os.environ.get('no_proxy') or 'localhost,127.0.0.1,::1'},{PROVIDER}"
    os.environ.update(HTTP_PROXY=proxy, HTTPS_PROXY=proxy, http_proxy=proxy, https_proxy=proxy,
                      NO_PROXY=bypass, no_proxy=bypass)
    ACTIVE = SessionLog(journal)
    if freeze.get("cohort") == "option-b":
        import socket
        from .isc_campaign_call_witness import BoundarySender, FD_ENV
        ACTIVE.receipts.boundary_sender = BoundarySender(socket.socket(fileno=int(os.environ.pop(FD_ENV))))
    if option_b:
        install_discovery()
    import model_tools
    from run_agent import AIAgent
    from tools.environments.local import LocalEnvironment
    from tools.process_registry import ProcessRegistry, process_registry

    class RecordedAgent(AIAgent):
        def _api_request_payload_for_hook(self, api_kwargs):
            keys = ("model", "messages", "tools", "tool_choice", "temperature", "top_p", "max_tokens",
                    "max_completion_tokens", "parallel_tool_calls", "stream", "reasoning_effort")
            return {key: api_kwargs[key] for key in keys if key in api_kwargs}

    # Keep Hermes' published terminal schema and scheduling settings.
    save_record(journal/"task.json", {"task": task, "working_directory": str(work), "launch_freeze": approval_sha256})
    from contextlib import nullcontext
    budget, sampling = 1800, {"temperature": 0, "top_p": 1}
    if option_b:
        from .isc_campaign_trial_profile import trial_seconds, SAMPLING, restricted_dispatch, restrict_schemas, verify_request
        budget, sampling = trial_seconds(assignment, freeze), SAMPLING
    agent = RecordedAgent(**({"platform": "cron"} if option_b else {}), model=MODEL, provider="custom", api_mode="chat_completions",
                          base_url=base_url, api_key=key,
                          enabled_toolsets=["terminal"], quiet_mode=True, skip_memory=True, skip_context_files=True,
                          skip_background_review=True, run_budget_seconds=budget,
                          max_tokens=4096, request_overrides=dict(sampling),
                          session_id=work.name)
    if option_b:
        if agent._api_max_retries != provider_attempts:
            raise ValueError("Hermes provider attempt limit differs from the trial profile")
        verify_hooks()
        restrict_schemas(agent)
    save_record(journal/"resolved-tools.json", agent.tools)
    if option_b:
        from agent.tool_guardrails import ToolCallGuardrailConfig
        from dataclasses import asdict
        guards = asdict(ToolCallGuardrailConfig.from_mapping({}, platform="cron"))
        guards["idempotent_tools"] = sorted(guards["idempotent_tools"])
        save_record(journal/"loop-policy.json", dict(model=MODEL, provider=PROVIDER,
                    platform="cron", max_turns=None, sampling=sampling, run_budget_seconds=budget,
                    api_max_retries=provider_attempts, guardrails=guards))
    conversation_closed = False
    try:
        with (restricted_dispatch() if option_b else nullcontext()), provider_wire(journal, provider_socket=provider_socket, on_request=ACTIVE.record_wire, validate_request=verify_request if option_b else None), ACTIVE.receipts.instrument(model_tools, LocalEnvironment, ProcessRegistry):
            try:
                outcome = agent.run_conversation(task, task_id=work.name)
            finally:
                ACTIVE.receipts.close_sessions(process_registry)
        save_record(journal/"hermes-outcome.json", outcome)
        if option_b:
            save_record(journal/"termination.json", {key: outcome.get(key) for key in
                        ("completed","failed","interrupted","partial","turn_exit_reason","api_calls","final_response")})
        conversation_closed = True
    finally:
        if ACTIVE.receipts.boundary_sender is not None:
            ACTIVE.receipts.boundary_sender.finish()
        ACTIVE.close_attempts()
        rows = [json.loads(path.read_bytes()) for path in sorted(journal.glob("shell-*.json"))]
        save_record(evidence/"shell-receipts.json", group_receipts(rows))
        save_record(evidence/"agent-status.json", {"dispatch_passed": conversation_closed})
        save_record(evidence/"agent-done.json", {"finished_monotonic_ns": time.monotonic_ns()})
