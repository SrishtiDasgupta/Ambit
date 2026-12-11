"""Append execution receipts around the pinned Hermes local terminal."""
from __future__ import annotations

from contextlib import contextmanager, ExitStack
from contextvars import ContextVar
from functools import wraps
from hashlib import sha256
from pathlib import Path
import json
import os
import socket
import threading
import time
from unittest.mock import patch
from uuid import uuid4

from .common_agent_terminal import save_record

CALL = ContextVar("ambit_campaign_shell_call", default=None)


def boot_ns() -> int:
    return time.clock_gettime_ns(time.CLOCK_BOOTTIME)


class ShellReceipts:
    """A tool call can spawn several processes and can return before they exit."""

    def __init__(self, journal: Path, *, boot: str | None = None, clock=boot_ns, boundary_sender=None):
        self.journal = journal
        self.boundary_sender = boundary_sender
        self.sessions = {}
        self.completed_sessions = {}
        self.session_lock = threading.Lock()
        self.clock = clock
        self.boot = boot or Path("/proc/sys/kernel/random/boot_id").read_text().strip()
        self.host = socket.gethostname()

    def emit(self, event: str, **fields: object) -> None:
        row = dict(event=event, host=self.host, boot_id=self.boot, boot_ns=self.clock(),
                   dispatch_tid=threading.get_native_id(), **fields)
        if self.boundary_sender is not None:
            self.boundary_sender.event(row)
        save_record(self.journal / f"shell-{uuid4().hex}.json", row)

    def event(self, event: str, **fields: object) -> None:
        """A storage exception is visible without changing a tool's result."""
        try:
            self.emit(event, **fields)
        except (OSError, ValueError, TypeError) as error:
            import sys
            print(f"AMBIT shell receipt failure for {event}: {error}", file=sys.stderr, flush=True)

    def returned(self, tool_name: str, args: dict, result: object, **metadata: object) -> None:
        self.event("hermes-return", tool=tool_name, args=args, result=result,
                   **{key: metadata.get(key) for key in ("api_request_id", "tool_call_id", "turn_id",
                                                        "status", "error_type", "duration_ms")})

        if tool_name == "terminal":
            try:
                payload = json.loads(result) if isinstance(result, str) else result
            except ValueError:
                return
            if isinstance(payload, dict) and payload.get("session_id") and (
                    args.get("background") is True or payload.get("exit_code") is None):
                key = (metadata.get("api_request_id"), metadata.get("tool_call_id"))
                sid = payload["session_id"]
                with self.session_lock:
                    self.sessions[key] = sid
                    code = self.completed_sessions.get(sid)
                if type(code) is int:
                    self.record_exit(key, sid, code)

    def record_exit(self, key: tuple, sid: str, code: int) -> None:
        with self.session_lock:
            if self.sessions.get(key) != sid:
                return
            del self.sessions[key]
        self.event("session-exit", api_request_id=key[0], tool_call_id=key[1],
                   session_id=sid, exit_code=code)

    def close_sessions(self, registry, *, timeout: float = 30) -> None:
        """Join the originating call to Hermes' terminal state by returned session ID."""
        deadline = time.monotonic() + timeout
        while True:
            with self.session_lock:
                pending = list(self.sessions.items())
            if not pending:
                return
            for (request, call), sid in pending:
                with self.session_lock:
                    code = self.completed_sessions.get(sid)
                if code is None:
                    session = registry.get(sid)
                    if session is not None and session.exited:
                        code = session.exit_code
                if type(code) is int:
                    self.record_exit((request, call), sid, code)
                elif time.monotonic() >= deadline:
                    with self.session_lock:
                        if self.sessions.pop((request, call), None) is None:
                            continue
                    self.event("session-exit-unobserved", api_request_id=request, tool_call_id=call,
                               session_id=sid)
                else:
                    continue
            if self.sessions:
                time.sleep(0.1)

    def dispatch(self, function):
        @wraps(function)
        def record(name, arguments, *args, **kwargs):
            identity = {key: kwargs.get(key) for key in ("api_request_id", "tool_call_id")}
            token = CALL.set(identity if name == "terminal" else None)
            self.event("dispatch", tool=name, args=arguments, **identity)
            try:
                return function(name, arguments, *args, **kwargs)
            except Exception as exc:
                self.event("dispatch-exception", exception=type(exc).__name__, **identity)
                raise
            finally:
                CALL.reset(token)
        return record

    def process(self, pid: int | None, argv: object, start: int, role: str, session_id: str | None = None) -> None:
        identity = CALL.get()
        if identity is None:
            return
        ticks, cgroup = None, None
        if pid:
            try:
                stat = (Path("/proc") / str(pid) / "stat").read_text().rsplit(")", 1)[1].split()
                ticks = int(stat[19])
                cgroup = (Path("/proc") / str(pid) / "cgroup").read_text()
            except (OSError, ValueError, IndexError):
                # The native fork inside the measured spawn window remains available.
                pass
        self.event("executor", pid=pid, argv=argv, start_ticks=ticks, cgroup=cgroup,
                   spawn_begin_ns=start, role=role, session_id=session_id, **identity)

    def foreground(self, function):
        @wraps(function)
        def record(environment, *args, **kwargs):
            start = self.clock()
            process = function(environment, *args, **kwargs)
            self.process(process.pid, process.args, start, "session_init" if kwargs.get("login") else "foreground")
            return process
        return record

    def background(self, function):
        @wraps(function)
        def record(registry, *args, **kwargs):
            start = self.clock()
            session = function(registry, *args, **kwargs)
            process = getattr(session, "process", None)
            pty = getattr(session, "_pty", None)
            argv = getattr(process, "args", None) if process is not None else getattr(pty, "argv", None)
            self.process(getattr(session, "pid", None), argv, start, "background", getattr(session, "id", None))
            return session
        return record

    def finished(self, function):
        @wraps(function)
        def record(registry, session):
            result = function(registry, session)
            if session.exited and type(session.exit_code) is int:
                with self.session_lock:
                    self.completed_sessions[session.id] = session.exit_code
                    keys = [key for key, sid in self.sessions.items() if sid == session.id]
                for key in keys:
                    self.record_exit(key, session.id, session.exit_code)
            return result
        return record

    @contextmanager
    def instrument(self, model_tools, local_environment, process_registry_type):
        with ExitStack() as stack:
            stack.enter_context(patch.object(model_tools, "handle_function_call",
                                             self.dispatch(model_tools.handle_function_call)))
            stack.enter_context(patch.object(local_environment, "_run_bash",
                                             self.foreground(local_environment._run_bash)))
            stack.enter_context(patch.object(process_registry_type, "spawn_local",
                                             self.background(process_registry_type.spawn_local)))
            if hasattr(process_registry_type, "_move_to_finished"):
                stack.enter_context(patch.object(process_registry_type, "_move_to_finished",
                                                 self.finished(process_registry_type._move_to_finished)))
            yield


def group_receipts(records: list[dict]) -> list[dict]:
    """Group by provider and call ID. Preserve missing or repeated observations."""
    calls = {}
    unmatched = []
    for row in records:
        request, call = row.get("api_request_id"), row.get("tool_call_id")
        if not request or not call:
            unmatched.append(dict(status="unmatched_identity", records=[row]))
            continue
        entry = calls.setdefault((request, call), [])
        entry.append(row)
    result = []
    for (request, call), rows in sorted(calls.items()):
        completions = [row for row in rows if row["event"] == "hermes-return"]
        executors = [row for row in rows if row["event"] == "executor" and row["role"] != "session_init"]
        status = "missing_return" if not completions else "multiple_returns" if len(completions) != 1 else "recorded"
        result.append(dict(api_request_id=request, tool_call_id=call, status=status,
                           executors=executors, records=rows))
    return result + unmatched


def evidence_key(request_id: str, call_id: str) -> str:
    return sha256((request_id + "\0" + call_id).encode()).hexdigest()
