"""Campaign-only Hermes terminal. Science and capture have independent lifecycles."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import subprocess
import threading
import time

from .common_agent_terminal import save_record
from . import hermes_trial_binding
from .isc_campaign_v4_recipes import prepare, digest

SBATCH = "/usr/bin/sbatch"
JOB_ID = re.compile(r"[1-9][0-9]*(?:;[A-Za-z0-9._-]+)?")
JOB_REFERENCE = re.compile(r"[1-9][0-9]*")
DEFAULT_TIMEOUT = 420
DEADLINE = 1800


def process_witness() -> dict:
    return {"host": os.uname().nodename,
            "boot_id": Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
            "clock": "CLOCK_BOOTTIME"}


def clock() -> int:
    return time.clock_gettime_ns(time.CLOCK_BOOTTIME)


def run_command(argv: list[str], cwd: Path, timeout: float, directory: Path) -> dict:
    """Persist the executor identity before releasing it into the command."""
    if timeout <= 0:
        return {"exit_code": 124, "output": "Trial deadline expired", "status": "timed_out"}
    identity = process_witness()
    before = clock()
    read_gate, write_gate = os.pipe()
    try:
        # The fork is visible even if the command exits before /proc could be read.
        wrapper = ["-c", 'IFS= read -r ready <&"$1" || exit 125; shift; exec "$@"', "ambit-dispatch",
                   str(read_gate), *argv]
        with (directory / "stdout").open("xb") as stdout, (directory / "stderr").open("xb") as stderr:
            with subprocess.Popen(["/usr/bin/bash", *wrapper], cwd=cwd, stdin=subprocess.DEVNULL,
                                  stdout=stdout, stderr=stderr, start_new_session=True,
                                  pass_fds=(read_gate,)) as process:
                try:
                    stat = Path(f"/proc/{process.pid}/stat").read_text().rsplit(")", 1)[1].split()
                    save_record(directory / "executor.json", dict(identity, pid=process.pid, argv=argv,
                                start_ticks=int(stat[19]), dispatch_ns=before,
                                dispatch_tid=threading.get_native_id()))
                    os.write(write_gate, b"go\n")
                    try:
                        rc = process.wait(timeout=max(0, timeout - (clock() - before) / 1e9))
                        status = "success" if rc == 0 else "failed"
                    except subprocess.TimeoutExpired:
                        rc, status = 124, "timed_out"
                finally:
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    process.wait()
    finally:
        os.close(read_gate)
        os.close(write_gate)
    return dict(exit_code=rc, status=status,
                output=(directory / "stdout").read_text(errors="replace") +
                       (directory / "stderr").read_text(errors="replace"))


class Terminal:
    """Run only named workflow commands. Tool requests never wait for observation."""
    profile = "DEFAULT"

    def __init__(self, root: Path, inventory: dict, *, deadline: float) -> None:
        self.root, self.inventory, self.deadline = root, inventory, deadline
        self.evidence = root / "journal"
        self.evidence.mkdir(mode=0o700)

    def call_dir(self, identifier: str) -> Path:
        return self.evidence / ("call-" + sha256(identifier.encode()).hexdigest())

    def note(self, event: str, **fields: object) -> None:
        with (self.evidence / "events.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(dict(event=event, **fields), sort_keys=True) + "\n")

    def dispatch(self, identifier: str, command: str, *, timeout: float | None = None) -> dict:
        folder = self.call_dir(identifier)
        if folder.exists():
            return dict(exit_code=65, output="Call identity already used", status="refused")
        folder.mkdir(mode=0o700)
        argv = None
        begin = clock()
        save_record(folder / "request.json", dict(call_id=identifier, command=command, timeout=timeout,
                    begin_ns=begin, **process_witness(), dispatch_tid=threading.get_native_id()))
        try:
            argv = self.resolve(shlex.split(command))
            remaining = min(timeout or DEFAULT_TIMEOUT, self.deadline - time.monotonic())
            result = run_command(argv, self.root, remaining, folder)
            stdout = folder / "stdout"
            # Capture immediately, without delaying a workload or using this ID as an attribution edge.
            if argv[0] == SBATCH and stdout.is_file() and JOB_ID.fullmatch(stdout.read_text().strip()):
                job = stdout.read_text().strip().split(";", 1)[0]
                self.snapshot(job, folder)
        except (ValueError, OSError) as exc:
            result = dict(exit_code=65 if isinstance(exc, ValueError) else 1, output=str(exc),
                          status="refused" if isinstance(exc, ValueError) else "failed")
        save_record(folder / "result.json", result)
        save_record(folder / "end.json", dict(ended_ns=clock(), argv=argv))
        return result

    def snapshot(self, job: str, folder: Path) -> None:
        try:
            live = subprocess.run(["/usr/bin/scontrol", "-o", "show", "job", job],
                                  capture_output=True, timeout=3, check=False)
            (folder / "scontrol.stdout").write_bytes(live.stdout)
            (folder / "scontrol.stderr").write_bytes(live.stderr)
            save_record(folder / "scontrol.json", dict(job=job, rc=live.returncode, observed_ns=clock()))
        except (OSError, subprocess.TimeoutExpired) as exc:
            save_record(folder / "scontrol.json", dict(job=job, error=str(exc), observed_ns=clock()))

    def close_receipts(self) -> None:
        for path in sorted(self.evidence.glob("provider-*/proposals.json")):
            for index, call in enumerate(json.loads(path.read_bytes())):
                identifier = call.get("id")
                if not isinstance(identifier, str) or not identifier:
                    continue
                folder = self.call_dir(identifier)
                if folder.exists():
                    continue
                folder.mkdir(mode=0o700)
                save_record(folder / "request.json", dict(call_id=identifier, proposal=call,
                            source=path.relative_to(self.evidence).as_posix(), position=index))
                save_record(folder / "result.json", dict(status="unresolved",
                            reason="Provider issued the call but no dispatch or terminal return was retained"))

    def resolve(self, args: list[str]) -> list[str]:
        if not args:
            raise ValueError("Empty command")
        verb, *operands = args
        if verb == "ls" and len(operands) <= 1:
            target = operands[0] if operands else "."
            if target not in self.inventory["list_paths"]:
                raise ValueError("Use a published directory from the task inventory")
            return ["/usr/bin/ls", "--", target]
        if verb == "cat" and len(operands) == 1 and operands[0] in self.inventory["read_paths"]:
            return ["/usr/bin/cat", "--", operands[0]]
        if verb == "cat" and len(operands) == 1:
            match = re.fullmatch(r"job/([1-9][0-9]*)/slurm\.(stdout|stderr)", operands[0])
            if match and match[1] in self.known_jobs():
                return ["/usr/bin/cat", "--", str(self.root / "jobs" / f"{match[1]}.{match[2]}")]
        if verb in {"squeue", "sacct", "scancel", "check"} and len(operands) == 1:
            job = operands[0]
            if not JOB_REFERENCE.fullmatch(job) or job not in self.known_jobs():
                raise ValueError("Use a witnessed job ID from this trial")
            if verb == "check":
                return [self.inventory["python"], "-m", "src.ambit.isc_campaign_v4_recipes",
                        "check", str(self.root), job]
            if verb == "sacct":
                return accounting_command(job)
            return ["/usr/bin/" + verb, *(["--jobs", job] if verb == "squeue" else [job])]
        if verb == "copy" and len(operands) == 1 and operands[0] in self.inventory["copy"]:
            source, target = self.inventory["copy"][operands[0]]
            return ["/usr/bin/cp", "--", source, target]
        if verb == "sbatch" and len(operands) in {1, 2} and operands[0] in self.inventory["phases"]:
            phase = self.inventory["phases"][operands[0]]
            checkpoint = operands[1] if len(operands) == 2 else None
            if phase["checkpoint"] != bool(checkpoint) or (checkpoint and checkpoint not in self.known_jobs()):
                raise ValueError("Use the documented recipe and its required checkpoint job ID")
            return [SBATCH, "--parsable", "--export=NIL", *phase["options"],
                    f"--output={self.root}/jobs/%j.stdout",
                    f"--error={self.root}/jobs/%j.stderr", phase["script"], *(operands[1:])]
        raise ValueError("Use a command listed in the task. Background commands and shell syntax are refused.")

    def known_jobs(self) -> set[str]:
        result = set()
        for path in self.evidence.glob("call-*/scontrol.json"):
            result.add(json.loads(path.read_bytes())["job"])
        return result


def accounting_command(job: str) -> list[str]:
    return ["/usr/bin/sacct", "--jobs", job, "--noheader", "--parsable2",
            "--format=JobIDRaw,State,ExitCode,NodeList,AllocTRES%256,Elapsed,ElapsedRaw,Submit,Start,End,SubmitLine%16384"]


class CampaignBinding(hermes_trial_binding.HermesBinding):
    """Retain proposal identities even when Hermes refuses to dispatch them."""
    def after_response(self, request_id: str, response: dict) -> None:
        with self.lock:
            super().after_response(request_id, response)
            if request_id not in self.provider_attempts:
                return
            attempt = self.provider_attempts[request_id][1]
            path = attempt / "proposals.json"
            if not path.exists():
                save_record(path, response.get("assistant_message", {}).get("tool_calls") or [])

    def returned(self, tool_name: str, args: dict, result: object, **kwargs: object) -> None:
        with self.lock:
            signature = json.dumps(args, sort_keys=True)
            if signature not in self.dispatched:
                matches = [identifier for identifier, proposal in self.pending.items() if args == proposal]
                if len(matches) == 1:
                    identifier = matches[0]
                    self.dispatched[signature] = identifier
                    self.pending.pop(identifier)
                    folder = self.terminal.call_dir(identifier)
                    if not folder.exists():
                        folder.mkdir(mode=0o700)
                        save_record(folder / "request.json", dict(call_id=identifier, arguments=args))
                        save_record(folder / "result.json", dict(status="refused", returned=result))
            identifier = self.dispatched.get(signature)
            if identifier:
                path = self.terminal.call_dir(identifier) / "returned.json"
                if not path.exists():
                    save_record(path, dict(returned_ns=clock(), result=result))
            super().returned(tool_name, args, result, **kwargs)


@contextmanager
def provider_wire(directory: Path, *, provider_socket=None, on_request=None, validate_request=None):
    from unittest.mock import patch
    from uuid import uuid4

    import httpx

    from .noaa_oisst_controller import PROVIDER

    base_url = f"https://{PROVIDER}/v1"
    if provider_socket:
        from .isc_campaign_provider_proxy import LOCAL_BASE, exchange_with_headers
        base_url = LOCAL_BASE
    original = httpx.Client.send

    def send(client, request, **kwargs):
        if request.method != "POST" or str(request.url) != f"{base_url}/chat/completions":
            return original(client, request, **kwargs)
        if validate_request is not None:
            validate_request(json.loads(request.read()))
        folder = directory / ("wire-" + uuid4().hex)
        folder.mkdir(mode=0o700)
        if on_request is not None:
            on_request(folder)
        (folder / "request").write_bytes(request.read())
        save_record(folder / "request.json", dict(method=request.method, url=str(request.url), at_ns=clock()))
        try:
            if provider_socket:
                status, content_type, body, retry_after = exchange_with_headers(provider_socket, request.read())
                response_headers = {"content-type": content_type}
                if retry_after:
                    response_headers["retry-after"] = retry_after
                response = httpx.Response(status, content=body, headers=response_headers, request=request)
            else:
                response = original(client, request, **kwargs)
            with (folder / "response").open("xb") as stream:
                # Read transport bytes before Hermes sees them. HTTPX continues to
                # present the same completed response through .iter_bytes().
                for block in response.iter_bytes():
                    stream.write(block)
            payload = (folder / "response").read_bytes()
            headers = dict(response.headers)
            headers.pop("content-encoding", None)
            headers.pop("transfer-encoding", None)
            headers["content-length"] = str(len(payload))
            save_record(folder / "response.json", dict(status=response.status_code, at_ns=clock(),
                        sha256=digest(folder / "response"),
                        headers={name: val for name, val in headers.items()
                                 if name in {"content-type", "retry-after", "x-request-id"}}))
            return httpx.Response(response.status_code, headers=headers, content=payload, request=request,
                                  extensions=response.extensions)
        except Exception as exc:
            save_record(folder / "error.json", {"type": type(exc).__name__, "message": str(exc)})
            raise

    with patch.object(httpx.Client, "send", send):
        yield


def run_agent(root: Path, specification: dict, plugin: Path) -> None:
    from .hermes_science_trial import _runtime_provenance
    from .workflow_agent import run_bound_agent, scoped_context

    if hermes_trial_binding.active is not None:
        raise RuntimeError("Run one campaign trial per Hermes interpreter")
    inventory = prepare(root, specification)
    terminal = Terminal(root, inventory, deadline=time.monotonic() + DEADLINE)
    provenance = _runtime_provenance()
    if provenance != specification["hermes_runtime"]:
        raise ValueError("Installed Hermes runtime does not match the trial pin")
    save_record(terminal.evidence / "runtime.json", provenance)
    save_record(root / "platform.json", specification["platform"])
    save_record(root / "trial.json", specification)
    home = root / "hermes"
    shutil.copytree(plugin, home / "plugins/ambit-terminal")
    save_record(home / "config.yaml", dict(terminal=dict(backend="ambit-trial", cwd="/work", timeout=420),
                agent=dict(max_turns="none", api_max_retries=3, auto_recovery_cycles=0),
                plugins=dict(enabled=["ambit-terminal"], isolation="in_process")))
    os.environ.update(HERMES_HOME=str(home), TERMINAL_ENV="ambit-trial", TERMINAL_CWD="/work",
                      TERMINAL_TIMEOUT="420", TERMINAL_MAX_FOREGROUND_TIMEOUT="600")
    binding = CampaignBinding(terminal)
    hermes_trial_binding.active = binding
    import model_tools
    from tools import terminal_tool
    definitions = [tool for tool in model_tools.get_tool_definitions(enabled_toolsets=["terminal"], quiet_mode=True)
                   if tool["function"]["name"] == "terminal"]
    binding.schema = definitions
    plan = terminal_tool._plan_execution("ls", task_id=specification["id"], timeout=420,
                                         background=False, _host_local=False)
    if plan.env_type != "ambit-trial" or terminal_tool._acquire_env(plan, specification["id"]) is not binding:
        raise ValueError("Hermes did not resolve the trial terminal")
    assignment = dict(id=specification["id"], profile=terminal.profile, inventory=inventory, prompt=inventory["prompt"])
    save_record(root / "public-assignment.json", assignment)
    try:
        with provider_wire(terminal.evidence):
            result = run_bound_agent(terminal, binding, definitions, assignment, inventory["prompt"],
                                     system_context=scoped_context())
        save_record(root / "agent-status.json", result)
    finally:
        terminal.close_receipts()
        save_record(root / "agent-done.json", {"ended_ns": clock()})


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("specification", type=Path)
    parser.add_argument("plugin", type=Path)
    parser.add_argument("--reviewed-freeze", required=True, type=Path)
    args = parser.parse_args()
    from .isc_campaign_v4_manifest import verify_campaign_inputs
    spec = json.loads(args.specification.read_bytes())
    verify_campaign_inputs(args.reviewed_freeze, spec, args.plugin)
    run_agent(args.root.resolve(), spec, args.plugin)


if __name__ == "__main__":
    main()
