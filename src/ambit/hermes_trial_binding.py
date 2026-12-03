"""Bind the upstream terminal backend to tool calls returned by the pinned provider."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import threading
import uuid

from .common_agent_terminal import TrialTerminal, save_record
from .noaa_oisst_controller import MODEL, PROVIDER


def terminal_proposal(call: dict) -> tuple[str, dict]:
    """Read a Hermes hook call or its wire representation without mixing the two."""
    if "function" in call and ("name" in call or "arguments" in call):
        raise ValueError("conflicting tool call representations")
    function = call.get("function", call)
    identifier = call["id"]
    args = json.loads(function["arguments"])
    if (function["name"] != "terminal" or not isinstance(identifier, str) or not 0 < len(identifier) <= 512
            or not isinstance(args, dict)):
        raise ValueError("invalid terminal proposal")
    return identifier, args


class HermesBinding:
    cwd = "/work"
    uses_host_filesystem = False

    def __init__(self, terminal: TrialTerminal) -> None:
        self.terminal = terminal
        self.lock = threading.RLock()
        self.request_id: str | None = None
        self.pending: dict[str, dict] = {}
        self.schema: list | None = None
        self.integrity_error: str | None = None
        self.dispatched: dict[str, str] = {}
        self.provider_attempts: dict[str, tuple[int, Path]] = {}

    def _directory(self, request_id: str) -> Path:
        return self.terminal.evidence / ("provider-" + hashlib.sha256(request_id.encode()).hexdigest())

    def _event(self, event: str, **fields) -> None:
        if hasattr(self.terminal, "note"):
            self.terminal.note(event, **fields)

    def before_request(self, request_id: str, request: dict, *, route: dict | None = None) -> None:
        with self.lock:
            self.pending.clear()
            self.dispatched.clear()
            active_request = self.request_id
            self.request_id = None
            directory = self._directory(request_id)
            identity = {"api_request_id": request_id, "route": route}
            attempt = 1
            prior = self.provider_attempts.get(request_id)
            if prior is not None:
                number, previous = prior
                if active_request != request_id or (previous / "response.json").exists():
                    self.integrity_error = "provider tried to reopen a closed request"
                    self._event("provider-reopen-refusal", api_request_id=request_id)
                    return
                # Hermes retries within one logical ID before its post-response hook.
                attempt = number + 1
                directory = directory.with_name(f"{directory.name}-attempt-{attempt}")
                identity.update(schema="ambit.provider-request-attempt/v1", api_attempt=attempt)
            directory.mkdir(mode=0o700)
            save_record(directory / "identity.json", identity)
            save_record(directory / "request.json", request)
            self.provider_attempts[request_id] = (attempt, directory)
            self._event("provider-request", api_request_id=request_id, source=directory.name+"/request.json")
            if route is not None and (str(route.get("base_url")).rstrip("/") != "https://" + PROVIDER + "/v1"
                                      or route.get("api_mode") != "chat_completions"):
                self.integrity_error = "provider endpoint or API mode differs from the qualification"
                return
            definitions = request.get("tools", [])
            if (request.get("model") != MODEL or not request.get("messages")
                    or [t.get("function", {}).get("name") for t in definitions] != ["terminal"]
                    or (self.schema is not None and self.schema != definitions)):
                self.integrity_error = "unexpected model, messages or resolved tool definitions"
                return
            self.schema = definitions
            self.request_id = request_id

    def after_response(self, request_id: str, response: dict) -> None:
        with self.lock:
            self.pending.clear()
            attempt = self.provider_attempts.get(request_id)
            if attempt is None or (attempt[1] / "response.json").exists():
                self.integrity_error = self.integrity_error or "provider response lacks an open request"
                self._event("provider-response-refusal", api_request_id=request_id)
                return
            _, directory = attempt
            save_record(directory / "response.json", response)
            self._event("provider-response", api_request_id=request_id, source=directory.name+"/response.json",
                        proposal_ids=[c.get("id") for c in response.get("assistant_message",{}).get("tool_calls") or []])
            if self.integrity_error:
                return
            if self.request_id != request_id or response.get("model") != MODEL:
                self.integrity_error = "provider request identity or resolved model mismatch"
                return
            for call in response["assistant_message"].get("tool_calls") or []:
                try:
                    identifier, args = terminal_proposal(call)
                    if identifier in self.pending:
                        raise ValueError("duplicate tool call identity")
                    self.pending[identifier] = args
                except (ValueError, KeyError, TypeError):
                    self.pending.clear()
                    self.integrity_error = "provider tool identity or arguments unavailable"
                    return

    @staticmethod
    def supported(args: dict) -> bool:
        return (isinstance(args.get("command"), str)
                and set(args) <= {"command", "timeout", "workdir", "background", "pty", "notify",
                                  "heartbeat", "persist_on_release"}
                and all(not args.get(k) for k in ("background", "pty", "notify", "heartbeat", "persist_on_release"))
                and args.get("workdir") in (None, "/work")
                and ("timeout" not in args or type(args["timeout"]) is int and 1 <= args["timeout"] <= 600))

    def guard(self, tool_name: str, args: dict, **kwargs: object) -> dict | None:
        with self.lock:
            if (self.integrity_error or tool_name != "terminal" or not self.supported(args)
                    or args not in self.pending.values()):
                self._event("guard-refusal", api_request_id=self.request_id, tool=tool_name, arguments=args)
                return {"action": "block", "message": self.integrity_error or
                        "Trial requires an issued foreground terminal call in /work."}
        return None

    def execute(self, command: str, timeout: int | None = None, *, cwd: str | None = None, **kwargs: object) -> dict:
        with self.lock:
            matches = [i for i, a in self.pending.items() if a.get("command") == command and self.supported(a)
                       and (a.get("timeout") is None or a.get("timeout") == timeout)]
            allowed = not self.integrity_error and cwd in (None, "/work") and len(matches) == 1
            source = "backend-" + uuid.uuid4().hex + ".json"
            save_record(self.terminal.evidence / source,
                        dict(api_request_id=self.request_id, command=command, timeout=timeout, cwd=cwd,
                             candidates=matches, call_id=matches[0] if allowed else None))
            self._event("backend-attempt", api_request_id=self.request_id, source=source,
                        call_id=matches[0] if allowed else None)
            if not allowed:
                return {"returncode": 65, "output": self.integrity_error or "no unique issued foreground command"}
            identifier = matches[0]
            args = self.pending.pop(identifier)
            self.dispatched[json.dumps(args, sort_keys=True)] = identifier
            result = self.terminal.dispatch(identifier, command, timeout=timeout)
            return {"returncode": result["exit_code"], "output": result["output"]}

    def returned(self, tool_name: str, args: dict, result: object, **kwargs: object) -> None:
        with self.lock:
            source = "tool-return-" + uuid.uuid4().hex + ".json"
            save_record(self.terminal.evidence / source,
                        dict(api_request_id=self.request_id, tool=tool_name, args=args, result=result,
                             call_id=self.dispatched.get(json.dumps(args, sort_keys=True))))
            self._event("tool-return", api_request_id=self.request_id, source=source,
                        call_id=self.dispatched.get(json.dumps(args, sort_keys=True)))

    def cleanup(self) -> None:
        """The trial owner preserves evidence and reconciles jobs after Hermes exits."""


# A fresh interpreter hosts exactly one trial. The provisioned plugin imports
# this module by its package name, as does the application that calls bind().
active: HermesBinding | None = None


def bind(terminal: TrialTerminal) -> HermesBinding:
    global active
    if active is not None:
        raise RuntimeError("Hermes is already bound to a trial")
    active = HermesBinding(terminal)
    return active
