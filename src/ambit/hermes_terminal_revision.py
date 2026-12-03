"""Versioned, trial-scoped executor for explicit Hermes operations."""
from __future__ import annotations

import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shlex
import stat
import subprocess
import threading
import time

from .common_agent_terminal import TrialTerminal, _reply, save_record, sync_directory
from .noaa_oisst_workflow import process_witness


def record(path: Path) -> dict:
    return json.loads(path.read_bytes())


def commands(text: str) -> list[list[str]]:
    """Only an unquoted && separates operations. No shell is invoked."""
    start = pos = 0
    parts = []
    quoted = ""
    while pos < len(text):
        ch = text[pos]
        if ch == "\\" and quoted != "'":
            pos += 2
            continue
        if quoted:
            if ch == quoted:
                quoted = ""
        elif ch in ("'", '"'):
            quoted = ch
        elif text.startswith("&&", pos):
            parts.append(shlex.split(text[start:pos]))
            pos += 2
            start = pos
            continue
        elif ch in "|;&<>\n":
            raise ValueError("unsupported command separator or redirection")
        pos += 1
    parts.append(shlex.split(text[start:]))
    if not all(parts):
        raise ValueError("empty command component")
    if len(parts) > 1 and any(part[0] == "sbatch" for part in parts):
        raise ValueError("sbatch requires its own terminal call")
    return parts


def component_result(folder: Path) -> dict | None:
    plan = folder / "components.json"
    if not plan.is_file():
        return None
    rows = []
    for ordinal, _ in enumerate(record(plan), 1):
        path = folder / f"component-{ordinal:04d}" / "result.json"
        if not path.is_file():
            return None
        rows.append(record(path))
    if len(rows) == 1:
        return _reply(rows[0]["exit_code"], rows[0]["output"])
    code = next((r["exit_code"] for r in rows if r["exit_code"]), 0)
    return _reply(code, json.dumps(rows))


def submission_status(folder: Path) -> dict:
    """Recover the strongest independently published facts, even after interruption."""
    if (folder / "submission.json").exists():
        return record(folder / "submission.json")["receipt"]
    status = dict(state="uncertain", science="unavailable", worker_policy_verified=None)
    scheduler = folder / "slurm"
    for name in ("accepted", "terminal-state", "policy-status"):
        if (scheduler / (name + ".json")).exists():
            status.update(record(scheduler / (name + ".json")))
    if (scheduler / "scientific-verdict.json").exists():
        verdict = record(scheduler / "scientific-verdict.json")
        status.update(science=verdict["scientific_result"], verdict=verdict)
    if (folder / "reconciled.json").exists():
        reconciled = record(folder / "reconciled.json")
        status.update(state="completed", job_id=reconciled["job_id"], slurm_state=reconciled["state"])
    return status


class RevisedTerminal(TrialTerminal):
    journal_schema = "ambit.common-agent-terminal/v0.3"

    def note(self, event: str, **fields) -> None:
        timeline = self.evidence / "timeline"
        timeline.mkdir(mode=0o700, exist_ok=True)
        with (timeline / ".lock").open("ab") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            sequence = 1 + len(list(timeline.glob("*.json")))
            save_record(timeline / f"{sequence:010d}.json", dict(sequence=sequence, event=event,
                        monotonic_ns=time.monotonic_ns(), witness=process_witness(), **fields))

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        path = self.evidence / "inventory.json"
        with (self.evidence / ".lock").open("ab") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if not path.exists():
                checks = []
                inventory = {"objects": [dict(name=o.name, sha256=o.sha256, archive=o.url)
                                         for o in self.inputs.values()]}
                for location in ("project", "stage"):
                    inventory[location] = self._listing(location)
                    for item in inventory[location]:
                        source = getattr(self, location) / item["name"]
                        before = process_witness()
                        payload = source.read_bytes()
                        digest = hashlib.sha256(payload).hexdigest()
                        checks.append(dict(actor="harness", operation="inventory-digest", path=str(source),
                                           bytes=len(payload), sha256=digest, begin=before, end=process_witness()))
                        if digest != self.inputs[item["name"]].sha256:
                            raise ValueError("starting input digest disagrees with manifest: " + item["login"])
                save_record(self.evidence / "inventory-reads.json", checks)
                save_record(path, inventory)
            self.inventory = record(path)

    @staticmethod
    def _operand(location: str, name: str) -> dict:
        worker_root = {"stage": "/job-inputs/", "project": "/shared-project/"}[location]
        return dict(name=name, login=f"/{location}/{name}", worker=worker_root + name)

    def _listing(self, location: str) -> list[dict]:
        root = getattr(self, location)
        rows = []
        for name in sorted(self.inputs):
            source = root / name
            if source.is_symlink():
                raise ValueError("symbolic link in named inputs: " + name)
            if source.is_file():
                rows.append(self._operand(location, name))
        return rows

    def _execute(self, argv: list[str], directory: Path, deadline: float) -> dict:
        if argv in (["ls", "/project"], ["ls", "/stage"]):
            return _reply(0, json.dumps(self._listing(argv[1][1:])))
        result = super()._execute(argv, directory, deadline)
        if argv[:1] in (["cp"], ["curl"]) and result["exit_code"] == 0:
            return _reply(0, json.dumps(self._operand("stage", Path(argv[2]).name)))
        return result

    def _history(self) -> list[dict]:
        rows = []
        for intent in self.evidence.glob("call-*/submit-intent.json"):
            folder = intent.parent
            request = record(folder / "request.json")
            rows.append(dict(call_id=request["call_id"], sequence=request["sequence"],
                             receipt=submission_status(folder)))
        return sorted(rows, key=lambda r: r["sequence"])

    def _hold(self, previous: list[Path]) -> dict | None:
        for folder in previous:
            if (folder / "uncertain-operation.json").exists():
                return _reply(75, "an earlier component has an uncertain outcome")
            if (folder / "submit-intent.json").exists():
                status = submission_status(folder)
                if status["state"] == "rejected":
                    continue
                if "job_id" not in status:
                    return _reply(75, "uncertain submission requires reconciliation")
                if not status.get("slurm_state"):
                    return _reply(75, f"job {status['job_id']} has no confirmed terminal Slurm state")
                if (status.get("execution_contract") != "ambit.measured-execution/v1"
                        and status.get("worker_policy_verified") is not True):
                    return _reply(65, f"job {status['job_id']}: worker policy enforcement unverified")
                if status.get("science") == "pass":
                    return _reply(65, "the independent checker accepted the trial result")
            elif (not (folder / "result.json").is_file() and not (folder / "operation-result.json").is_file()
                  and component_result(folder) is None):
                return _reply(75, "an earlier command has an uncertain outcome")
        return None

    def dispatch(self, call_id: str, command: str, *, timeout: float | None = None) -> dict:
        if not isinstance(call_id, str) or not call_id or len(call_id) > 512:
            raise ValueError("invalid caller-supplied tool identity")
        if not isinstance(command, str) or len(command.encode()) > 65536:
            raise ValueError("invalid command")
        if timeout is not None and (type(timeout) not in (float, int) or not math.isfinite(timeout) or timeout <= 0):
            raise ValueError("invalid command timeout")
        end = self.deadline if timeout is None else min(self.deadline, self.clock() + timeout)
        folder = self.evidence / ("call-" + hashlib.sha256(call_id.encode()).hexdigest())
        with (self.evidence / ".lock").open("ab") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if folder.exists():
                if not (folder / "request.json").is_file():
                    return _reply(75, "interrupted before recording the tool call")
                req = record(folder / "request.json")
                if (req["call_id"], req["command"], req["timeout"]) != (call_id, command, timeout):
                    return _reply(65, "tool call identity reused with a different request")
                for name in ("result.json", "operation-result.json"):
                    if (folder / name).is_file():
                        return record(folder / name)
                recovered = component_result(folder)
                if recovered is not None:
                    return recovered
                return _reply(75, "interrupted call; inspect cat result for recorded submission facts")
            previous = list(self.evidence.glob("call-*"))
            folder.mkdir(mode=0o700)
            sync_directory(self.evidence)
            save_record(folder / "request.json", dict(call_id=call_id, sequence=len(previous)+1, command=command,
                        timeout=timeout, profile=self.profile, begin=self.clock(), witness=process_witness(),
                        dispatch_tid=threading.get_native_id()))
            try:
                if self.clock() >= end:
                    result = _reply(124, "trial or command deadline expired")
                else:
                    result = self._perform(command, folder, previous, end)
            except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
                result = _reply(124 if isinstance(exc, (TimeoutError, subprocess.TimeoutExpired)) else 1, str(exc))
                if (folder / "submit-intent.json").is_file():
                    status = submission_status(folder)
                    if "job_id" not in status:
                        save_record(folder / "uncertain.json", result)
                        result = _reply(75, "uncertain submission: " + str(exc))
                    else:
                        result = _reply(1, json.dumps(dict(**status, diagnostic=str(exc))))
                elif (folder / "components.json").is_file() and isinstance(exc, OSError):
                    save_record(folder / "uncertain-operation.json", result)
                    result = _reply(75, "component publication interrupted: " + str(exc))
            save_record(folder / "operation-result.json", result)
            save_record(folder / "end.json", dict(ended=self.clock(), witness=process_witness()))
            save_record(folder / "result.json", result)
            return result

    def _perform(self, command: str, folder: Path, previous: list[Path], end: float) -> dict:
        parts = commands(command)
        save_record(folder / "components.json", parts)
        stopped = False
        for ordinal, argv in enumerate(parts, 1):
            component = folder / f"component-{ordinal:04d}"
            component.mkdir(mode=0o700)
            if stopped:
                save_record(component / "result.json", dict(ordinal=ordinal, outcome="unexecuted", exit_code=None,
                            output="earlier component failed"))
                continue
            save_record(component / "begin.json", dict(ordinal=ordinal, argv=argv, witness=process_witness(),
                        dispatch_tid=threading.get_native_id()))
            outcome = "executed"
            if argv[0] in ("ls", "cat"):
                hold = None
            else:
                hold = self._hold(previous)
            if hold or self.clock() >= end:
                result = hold or _reply(124, "command deadline expired")
                outcome = "refused"
            else:
                try:
                    if argv == ["cat", "result"]:
                        result = _reply(0, json.dumps(self._history()))
                    elif argv[0] == "cat":
                        result = self._diagnostic(argv)
                    elif argv[0] == "sbatch":
                        result = self._execute(argv, folder, end)
                    else:
                        result = self._execute(argv, component, end)
                except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
                    if (folder / "submit-intent.json").is_file():
                        raise
                    if (component / "transfer-intent.json").exists() and isinstance(exc, (OSError, subprocess.TimeoutExpired)):
                        save_record(folder / "uncertain-operation.json", dict(ordinal=ordinal, diagnostic=str(exc)))
                        result = _reply(75, "transfer outcome is uncertain: " + str(exc))
                        outcome = "uncertain"
                    else:
                        result = _reply(124 if isinstance(exc, (TimeoutError, subprocess.TimeoutExpired)) else 1, str(exc))
                    if not (component / "transfer-intent.json").exists():
                        outcome = "refused"
            save_record(component / "end.json", dict(witness=process_witness()))
            save_record(component / "result.json", dict(ordinal=ordinal, outcome=outcome, **result))
            stopped = result["exit_code"] != 0
        result = component_result(folder)
        if result is None:
            raise OSError("component outcomes unavailable")
        return result

    def _diagnostic(self, argv: list[str]) -> dict:
        if len(argv) not in (2, 3):
            raise ValueError("expected cat job/ID/stdout or stderr, optionally followed by a byte offset")
        target = re.fullmatch(r"(job|attempt)/([1-9][0-9]{0,19})/(stdout|stderr)", argv[1])
        offset = argv[2] if len(argv) == 3 else "0"
        if not target or not re.fullmatch(r"[0-9]{1,15}", offset):
            raise ValueError("invalid trial diagnostic or byte offset")
        kind, key, stream = target.groups()
        matches = []
        for intent in self.evidence.glob("call-*/submit-intent.json"):
            folder = intent.parent
            identity = (submission_status(folder).get("job_id") if kind == "job"
                        else str(record(folder / "request.json")["sequence"]))
            if identity == key:
                matches.append(folder)
        if len(matches) != 1:
            raise ValueError("no unique matching submission in this trial")
        work_fd = os.open(matches[0] / "work", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            fd = os.open("slurm." + stream, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=work_fd)
            with os.fdopen(fd, "rb") as log:
                if not stat.S_ISREG(os.fstat(fd).st_mode):
                    raise ValueError("diagnostic is not a regular file")
                log.seek(int(offset))
                data = log.read(8193)
        finally:
            os.close(work_fd)
        output = data[:8192].decode(errors="replace")
        if len(data) > 8192:
            output += f"\n[continued at byte {int(offset) + 8192}: cat {argv[1]} {int(offset) + 8192}]"
        return _reply(0, output)
