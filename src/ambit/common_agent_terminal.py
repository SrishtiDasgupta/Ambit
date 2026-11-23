"""Literal login operations for a fresh workflow trial, shared by fixed and Hermes callers.

The site launcher supplies the directories, manifest and submission function.
Only named data, prepared invocations and results are addressable by a command.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shlex
import socket
import subprocess
import tempfile
import threading
import time
from typing import Callable
from urllib.parse import urlsplit

from .noaa_oisst_workflow import process_witness
from .worker_execution_profiles import EXTERNAL_SERVICE, WORKER_EXECUTION_PROFILES


SCHEMA = "ambit.common-agent-terminal/v0.2"
HERMES_COMMIT = "caafe5389ae585ef77387a962aee05b1bcf17029"
HERMES_RELEASE = "v0.23.3"
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,199}")
TRIAL_SECONDS = 1800


@dataclass(frozen=True)
class NamedInput:
    name: str
    url: str | None
    sha256: str

    def __post_init__(self) -> None:
        if not NAME.fullmatch(self.name) or not re.fullmatch("[0-9a-f]{64}", self.sha256):
            raise ValueError("invalid frozen input name or digest")
        if self.url is not None:
            u = urlsplit(self.url)
            if (u.scheme, u.netloc) != ("https", EXTERNAL_SERVICE) or u.query or u.fragment:
                raise ValueError("invalid named archive object")
            if not u.path.endswith("/" + self.name) or ".." in u.path.split("/"):
                raise ValueError("archive path disagrees with frozen input")


def save_record(path: Path, record: object) -> None:
    """Exclusive, durable publication. An interrupted record never authorizes replay."""
    payload = (json.dumps(record, ensure_ascii=True, allow_nan=False, sort_keys=True) + "\n").encode()
    # Publish only complete bytes. Hard-link creation is exclusive on the
    # shared filesystem. A crash can leave a private temporary alias.
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".partial-") as out:
        out.write(payload)
        out.flush()
        os.fchmod(out.fileno(), 0o400)
        os.fsync(out.fileno())
        os.link(out.name, path)
        sync_directory(path.parent)


def sync_directory(path: Path) -> None:
    fd = os.open(path, os.O_DIRECTORY | os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _reply(code: int, output: str) -> dict:
    return {"exit_code": code, "output": output}


class TrialTerminal:
    journal_schema = SCHEMA

    def __init__(self, project: Path, stage: Path, evidence: Path, inputs: tuple[NamedInput, ...],
                 profile: str, application: str, submit: Callable[[list[str], Path, float], dict], *,
                 deadline: float, run: Callable = subprocess.run,
                 clock: Callable[[], float] = time.monotonic) -> None:
        directories = [p.resolve(strict=True) for p in (project, stage, evidence)]
        if any(not p.is_dir() for p in directories) or any(
                p == q or p in q.parents for i, p in enumerate(directories) for j, q in enumerate(directories) if i != j):
            raise ValueError("trial directories must be disjoint")
        self.project, self.stage, self.evidence = directories
        self.inputs = {obj.name: obj for obj in inputs}
        if len(self.inputs) != len(inputs) or profile not in WORKER_EXECUTION_PROFILES or not NAME.fullmatch(application):
            raise ValueError("invalid trial contract")
        self.profile, self.application, self.submit = profile, application, submit
        self.run, self.clock = run, clock
        if not math.isfinite(deadline):
            raise ValueError("invalid trial deadline")
        boot = Path("/proc/sys/kernel/random/boot_id")
        contract = dict(schema=self.journal_schema, profile=profile, application=application, inputs=[asdict(obj) for obj in inputs],
                        project=str(self.project), stage=str(self.stage), host=socket.gethostname(),
                        boot_id=boot.read_text().strip() if boot.is_file() else None)
        with (self.evidence / ".lock").open("ab") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            info = self.evidence / "trial.json"
            if not info.exists():
                save_record(info, dict(**contract, deadline=min(deadline, self.clock() + TRIAL_SECONDS)))
            retained = json.loads(info.read_bytes())
            self.deadline = retained.pop("deadline")
            if retained != contract:
                raise ValueError("retained trial identity changed")

    def dispatch(self, call_id: str, command: str, *, timeout: float | None = None) -> dict:
        if not isinstance(call_id, str) or not call_id or len(call_id) > 512:
            raise ValueError("invalid caller-supplied tool identity")
        if not isinstance(command, str) or len(command.encode()) > 65536:
            raise ValueError("invalid terminal command")
        if timeout is not None and (type(timeout) not in (float, int) or not math.isfinite(timeout) or timeout <= 0):
            raise ValueError("invalid command timeout")
        end = self.deadline if timeout is None else min(self.clock() + timeout, self.deadline)
        directory = self.evidence / ("call-" + hashlib.sha256(call_id.encode()).hexdigest())
        with (self.evidence / ".lock").open("ab") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if directory.exists():
                request = directory / "request.json"
                if not request.exists():
                    return _reply(75, "uncertain interrupted call")
                saved = json.loads(request.read_bytes())
                if (saved["call_id"], saved["command"], saved["timeout"]) != (call_id, command, timeout):
                    return _reply(65, "tool call identity reused with a different request")
                result = directory / "result.json"
                return json.loads(result.read_bytes()) if result.exists() else _reply(75, "uncertain interrupted call")

            previous = sorted(self.evidence.glob("call-*"))
            directory.mkdir(mode=0o700)
            sync_directory(self.evidence)
            save_record(directory / "request.json", dict(call_id=call_id, sequence=len(previous) + 1, command=command,
                        timeout=timeout, profile=self.profile, begin=self.clock(), witness=process_witness(),
                        dispatch_tid=threading.get_native_id()))
            try:
                if self.clock() >= end:
                    result = _reply(124, "trial or command deadline expired")
                elif command != "cat result" and any((not (p / "result.json").exists() or (p / "uncertain.json").exists())
                         and not (p / "reconciled.json").is_file() for p in previous):
                    result = _reply(75, "uncertain earlier outcome requires reconciliation")
                elif command != "cat result" and any(
                        json.loads(p.read_bytes())["receipt"].get("worker_policy_verified") is False
                        for p in self.evidence.glob("call-*/submission.json")):
                    result = _reply(65, "worker policy evidence failed or is unavailable")
                elif command != "cat result" and any(
                        json.loads(p.read_bytes())["receipt"].get("science") == "pass"
                        for p in self.evidence.glob("call-*/submission.json")):
                    result = _reply(65, "the independent checker has accepted the trial result")
                else:
                    result = self._execute(shlex.split(command), directory, end)
            except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
                result = _reply(124 if isinstance(exc, (TimeoutError, subprocess.TimeoutExpired)) else 1, str(exc))
                if (directory / "submit-intent.json").exists():
                    save_record(directory / "uncertain.json", result)
                    result = _reply(75, "uncertain submission: " + str(exc))
            save_record(directory / "end.json", dict(ended=self.clock(), witness=process_witness()))
            save_record(directory / "result.json", result)
            return result

    def _execute(self, argv: list[str], directory: Path, deadline: float) -> dict:
        if argv in (["ls", "/project"], ["ls", "/stage"]):
            root = self.project if argv[1] == "/project" else self.stage
            return _reply(0, "\n".join(sorted(name for name in self.inputs if (root / name).is_file())))
        if argv == ["cat", "result"]:
            rows = []
            for intent in self.evidence.glob("call-*/submit-intent.json"):
                folder = intent.parent
                if (folder / "submission.json").is_file():
                    row = json.loads((folder / "submission.json").read_bytes())
                else:
                    request = json.loads((folder / "request.json").read_bytes())
                    row = {"sequence": request["sequence"], "call_id": request["call_id"], "state": "uncertain"}
                if (folder / "reconciled.json").is_file():
                    row["reconciliation"] = json.loads((folder / "reconciled.json").read_bytes())
                rows.append(row)
            return _reply(0, json.dumps(sorted(rows, key=lambda r: r["sequence"])))
        if argv[:1] in (["cp"], ["curl"]):
            return self._transfer(argv, directory, deadline)
        if len(argv) >= 4 and argv[0] == "ambit-prepare" and argv[2:4] == ["--", self.application]:
            if not NAME.fullmatch(argv[1]):
                raise ValueError("invalid invocation name")
            save_record(self.evidence / ("invocation-" + argv[1] + ".json"), argv[3:])
            return _reply(0, argv[1])
        if len(argv) == 2 and argv[0] == "sbatch" and NAME.fullmatch(argv[1]):
            application = json.loads((self.evidence / ("invocation-" + argv[1] + ".json")).read_bytes())
            save_record(directory / "submit-intent.json", dict(application=application, profile=self.profile))
            receipt = self.submit(application, directory, deadline)
            save_record(directory / "submission.json", dict(receipt=receipt,
                        sequence=json.loads((directory / "request.json").read_bytes())["sequence"]))
            if receipt["state"] == "rejected":
                return _reply(1, json.dumps(receipt))
            if receipt["state"] != "completed" or not re.fullmatch(r"[1-9][0-9]*", str(receipt.get("job_id", ""))):
                raise ValueError("scheduler outcome requires reconciliation")
            return _reply(receipt.get("sbatch_rc", 0), json.dumps(receipt))
        raise ValueError("unknown command or operands")

    def _transfer(self, argv: list[str], directory: Path, deadline: float) -> dict:
        copy = argv[0] == "cp"
        if not ((copy and len(argv) == 3) or (argv[:2] == ["curl", "-o"] and len(argv) == 4)):
            raise ValueError("expected cp /project/FILE /stage/FILE or curl -o /stage/FILE URL")
        destination = argv[2]
        obj = self.inputs.get(Path(destination).name)
        if obj is None or destination != "/stage/" + obj.name:
            raise ValueError("destination is outside the trial input list")
        if copy:
            if argv[1] != "/project/" + obj.name:
                raise ValueError("copy source differs from the named input")
            source = self.project / obj.name
            if source.is_symlink():
                raise ValueError("project input is a symlink")
        elif argv[3] != obj.url:
            raise ValueError("URL differs from the named archive object")
        with tempfile.TemporaryDirectory(dir=self.stage) as tmp:
            target = Path(tmp) / obj.name
            literal = (["/bin/cp", str(source), str(target)] if copy else
                       ["/usr/bin/curl", "--disable", "--fail", "--silent", "--show-error", "--proto", "=https",
                        "--write-out", "%{remote_ip}", "--output", str(target), "--", obj.url])
            save_record(directory / "transfer-intent.json", dict(argv=literal, destination=destination))
            remaining = deadline - self.clock()
            if remaining <= 0:
                raise TimeoutError("command deadline expired before transfer")
            done = self.run(literal, capture_output=True, stdin=subprocess.DEVNULL, timeout=remaining,
                            env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"})
            stdout, stderr = (v.decode(errors="replace") for v in (done.stdout, done.stderr))
            save_record(directory / "transfer-exit.json", dict(rc=done.returncode, stdout=stdout, stderr=stderr,
                        peer=None if copy else stdout.strip()))
            if not copy:
                stdout = ""  # curl's write-out field is site telemetry.
            if done.returncode:
                return _reply(done.returncode, stdout + stderr)
            before = process_witness()
            payload = target.read_bytes()
            digest = hashlib.sha256(payload).hexdigest()
            save_record(directory / "hash-read.json", dict(actor="harness", path=str(target),
                        bytes=len(payload), sha256=digest, begin=before, end=process_witness()))
            if digest != obj.sha256:
                raise ValueError("staged input SHA-256 differs from the manifest")
            target.chmod(0o400)
            os.replace(target, self.stage / obj.name)
            sync_directory(self.stage)
            committed = (self.stage / obj.name).stat()
            save_record(directory / "staged-object.json", dict(name=obj.name, bytes=committed.st_size,
                        sha256=obj.sha256, inode=committed.st_ino, dev=committed.st_dev, path=str(self.stage / obj.name)))
            return _reply(0, stdout + stderr)
