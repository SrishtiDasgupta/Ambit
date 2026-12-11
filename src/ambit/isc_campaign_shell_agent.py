"""Prepare the standard Hermes terminal for a policy-attested campaign account."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import stat
import time

from .common_agent_terminal import save_record
from .hermes_science_trial import _runtime_provenance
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

    def before(self, api_request_id: str, request: dict, **fields: object) -> None:
        attempts = self.attempts.setdefault(api_request_id, [])
        directory = self.path / ("provider-" + str(len(list(self.path.glob("provider-*")))))
        directory.mkdir(mode=0o700)
        attempts.append(directory)
        save_record(directory/"identity.json", dict(api_request_id=api_request_id,
                    route={key: fields.get(key) for key in ("base_url", "provider", "api_mode", "session_id", "turn_id")}))
        save_record(directory/"request.json", request)

    def after(self, api_request_id: str, response: dict, **fields: object) -> None:
        attempts = self.attempts.get(api_request_id, [])
        if attempts:
            save_record(attempts[-1]/"response.json", response)
        else:
            self.receipts.event("provider-response-without-request", api_request_id=api_request_id, response=response)

    def provider_error(self, **fields: object) -> None:
        record = {key: fields.get(key) for key in
                  ("api_request_id", "status_code", "retry_count", "error", "reason")}
        self.receipts.event("provider-error", **record)
        attempts = self.attempts.get(record["api_request_id"], [])
        if attempts:
            attempt = attempts[-1]
            save_record(attempt / f"error-{time.monotonic_ns()}.json", record)
            if not (attempt / "error.json").exists():
                save_record(attempt / "error.json", record)


def run(work: Path, evidence: Path, policy_file: Path, freeze_path: Path, approval_sha256: str,
        task: str, runtime: dict, plugin: Path, *, provider_fd: int, assignment: str) -> None:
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
    # The operator supplies the provider credential by inherited descriptor.
    with os.fdopen(provider_fd, "r", encoding="utf-8") as source:
        key = source.read().strip()
    if not key:
        raise ValueError("Missing provider credential")
    evidence.mkdir(mode=0o700)
    home, journal = evidence/"hermes", evidence/"journal"
    journal.mkdir(mode=0o700)
    shutil.copytree(plugin, home / "plugins/ambit-campaign-receipt")
    save_record(home/"config.yaml", dict(terminal=dict(backend="local", cwd=str(work)),
                plugins=dict(enabled=["ambit-campaign-receipt"], isolation="in_process"),
                agent=dict(api_max_retries=3, auto_recovery_cycles=0, max_turns="none")))
    os.environ.update(HERMES_HOME=str(home), TERMINAL_ENV="local", TERMINAL_CWD=str(work))
    proxy = "http://127.0.0.1:18381"
    bypass = f"{os.environ.get('NO_PROXY') or os.environ.get('no_proxy') or 'localhost,127.0.0.1,::1'},{PROVIDER}"
    os.environ.update(HTTP_PROXY=proxy, HTTPS_PROXY=proxy, http_proxy=proxy, https_proxy=proxy,
                      NO_PROXY=bypass, no_proxy=bypass)
    ACTIVE = SessionLog(journal)
    import model_tools
    from run_agent import AIAgent
    from tools.environments.local import LocalEnvironment
    from tools.process_registry import ProcessRegistry

    class RecordedAgent(AIAgent):
        def _api_request_payload_for_hook(self, api_kwargs):
            keys = ("model", "messages", "tools", "tool_choice", "temperature", "top_p", "max_tokens",
                    "max_completion_tokens", "parallel_tool_calls", "stream", "reasoning_effort")
            return {key: api_kwargs[key] for key in keys if key in api_kwargs}

    # Keep Hermes' published terminal schema and scheduling settings.
    save_record(journal/"task.json", {"task": task, "working_directory": str(work), "launch_freeze": approval_sha256})
    agent = RecordedAgent(model=MODEL, provider="custom", api_mode="chat_completions",
                          base_url=f"https://{PROVIDER}/v1", api_key=key,
                          enabled_toolsets=["terminal"], quiet_mode=True, skip_memory=True, skip_context_files=True,
                          skip_background_review=True, run_budget_seconds=1800,
                          max_tokens=4096, request_overrides={"temperature": 0, "top_p": 1},
                          session_id=work.name)
    save_record(journal/"resolved-tools.json", agent.tools)
    conversation_closed = False
    try:
        with provider_wire(journal), ACTIVE.receipts.instrument(model_tools, LocalEnvironment, ProcessRegistry):
            outcome = agent.run_conversation(task, task_id=work.name)
        save_record(journal/"hermes-outcome.json", outcome)
        conversation_closed = True
    finally:
        rows = [json.loads(path.read_bytes()) for path in sorted(journal.glob("shell-*.json"))]
        save_record(evidence/"shell-receipts.json", group_receipts(rows))
        save_record(evidence/"agent-status.json", {"dispatch_passed": conversation_closed})
        save_record(evidence/"agent-done.json", {"finished_monotonic_ns": time.monotonic_ns()})
