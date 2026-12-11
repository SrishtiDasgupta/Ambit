"""Reconcile and hash the retained evidence without modifying trial products."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from tarfile import TarError
from pathlib import Path, PurePosixPath

from .common_agent_terminal import save_record
from .isc_campaign_proxy_evidence import access_rows
from .isc_campaign_v4_recipes import digest, read
from .isc_campaign_shell_index import SHELL_RECEIPTS, read_groups
from .isc_scope_replay_source import read_transport
from .isc_e1a_binding import parse_snapshot

SCHEMA = "ambit.isc-campaign-evidence/v1"
SACCT = ("job", "state", "exit_code", "nodelist", "alloctres", "elapsed", "elapsed_raw",
         "submit", "start", "end", "submitline")
CHANNELS = ("process", "success", "filesystem", "network-connect", "network-dns")
TERMINAL_STATES = {"BOOT_FAIL", "CANCELLED", "COMPLETED", "DEADLINE", "FAILED", "NODE_FAIL",
                   "OUT_OF_MEMORY", "PREEMPTED", "REVOKED", "TIMEOUT"}


def accounting(text: str) -> list[dict]:
    rows = []
    for line in text.splitlines():
        if not line.strip():
            continue
        fields = line.split("|", len(SACCT) - 1)
        if len(fields) != len(SACCT):
            raise ValueError("Malformed sacct row")
        rows.append(dict(zip(SACCT, fields)))
    return rows


def relative_path(root: Path, name: str) -> Path:
    relative = PurePosixPath(name)
    if not relative.parts or relative.is_absolute() or ".." in relative.parts:
        raise ValueError(f"Unexpected evidence path {name}")
    path = root / relative
    if not path.resolve().is_relative_to(root.resolve()) or path.is_symlink():
        raise ValueError(f"Unexpected evidence symlink {name}")
    return path


def verify_campaign_inputs(freeze_path: Path, spec: dict, plugin: Path) -> None:
    freeze = read(freeze_path)
    if freeze.get("schema") != "ambit.isc-campaign-freeze/v1":
        raise ValueError("Wrong campaign freeze format")
    slot = next((row for row in freeze["slots"] if row["id"] == spec["id"]), None)
    if slot is None or (slot["route"], slot["task_variant"]) != (spec["workflow"], spec["cohort"]):
        raise ValueError("Trial assignment differs from the frozen slot")
    if spec["hosts"] != freeze["campaign_hosts"] or spec["observer_release"] != freeze["observer_release"]:
        raise ValueError("Trial placement or observer differs from freeze")
    if spec.get("approved_package_sha256") != digest(freeze_path):
        raise ValueError("The reviewed campaign package digest is absent or mismatched")
    if not freeze["launch_authorized"]:
        raise ValueError("This review freeze has zero campaign start authorization")
    if digest(plugin / "__init__.py") != freeze["plugin_sha256"]:
        raise ValueError("Hermes plugin differs from freeze")
    if digest(Path(spec["runtime"])) != freeze["launcher_runtime_sha256"]:
        raise ValueError("Launcher runtime differs from freeze")
    if spec.get("inputs") != freeze["fixture_pins"][spec["workflow"]]:
        raise ValueError("Trial inputs differ from freeze")


def build_manifest(root: Path) -> dict:
    unmatched = []

    def issue(kind: str, item: str, reason: str) -> None:
        unmatched.append(dict(kind=kind, item=item, reason=reason))

    def load(name: str, default):
        try:
            return read(relative_path(root, name))
        except (ValueError, OSError) as exc:
            issue("artifact", name, str(exc))
            return default

    trial = load("trial.json", {})
    platform = load("platform.json", {})
    agent = load("agent-status.json", {})
    transcript = load("journal/hermes-outcome.json", {})
    if not transcript:
        issue("transcript", "hermes-outcome", "Conversation is absent or empty")
    if agent.get("dispatch_passed") is not True:
        issue("provider", "integrity", "Missing or failed agent evidence integrity")
    fingerprint_fields = {"kernel", "btf_sha256", "bpf_sha256", "packages", "slurm_conf_sha256", "host_id", "vcpus"}
    for host in sorted(set(trial.get("hosts", [])) | {"white-lion-login"}):
        row = platform.get(host, {})
        for key in sorted(fingerprint_fields):
            if not row.get(key):
                issue("platform", host, f"Missing {key}")

    proposals = Counter()
    provider_requests = sorted(root.glob("journal/provider-*/request.json"))
    wires = sorted(root.glob("journal/wire-*/request.json"))
    for wire in wires:
        base = wire.parent.relative_to(root).as_posix()
        if not wire.with_name("request").is_file() or not (
                wire.with_name("response.json").is_file() or wire.with_name("error.json").is_file()):
            issue("provider", base, "Transport attempt is missing the request or a terminal response/error")
        elif wire.with_name("response.json").is_file():
            response = load(base + "/response.json", {})
            try:
                body = relative_path(root, base + "/response")
                if digest(body) != response.get("sha256") or not isinstance(response.get("status"), int):
                    raise ValueError("Wire response digest or status differs")
            except (OSError, ValueError) as error:
                issue("provider", base, str(error))
    if len(wires) != len(provider_requests):
        issue("provider", "wire", "Provider hook and retained transport-attempt counts differ")
    if not provider_requests:
        issue("provider", "requests", "No provider request is retained")
    provider_errors = set()
    for path in sorted(root.glob("journal/provider-error-*.json")):
        row = load(path.relative_to(root).as_posix(), {})
        provider_errors.add(row.get("api_request_id"))
    for path in provider_requests:
        base = path.parent.relative_to(root).as_posix()
        identity = load(base + "/identity.json", {})
        response = path.with_name("response.json")
        if not response.is_file():
            if identity.get("api_request_id") not in provider_errors and not path.with_name("error.json").is_file():
                issue("provider", base, "Neither response nor related provider error was retained")
            continue
        row = load(base + "/response.json", {})
        for index, call in enumerate(row.get("assistant_message", {}).get("tool_calls") or []):
            if call.get("id"):
                proposals[call["id"]] += 1
            else:
                issue("call", f"{base}:{index}", "Provider proposal ID is absent")

    receipts, job_results, direct_snapshots = {}, set(), {}
    if (root / SHELL_RECEIPTS).is_file():
        try:
            receipts, shell_issues = read_groups(relative_path(root, SHELL_RECEIPTS))
            for item, reason in shell_issues:
                issue("call", item, reason)
        except (OSError, ValueError, KeyError, TypeError) as error:
            issue("call", SHELL_RECEIPTS, str(error))
    for path in sorted(root.glob("journal/call-*/request.json")):
        base = path.parent.relative_to(root).as_posix()
        request = load(base + "/request.json", {})
        identifier = request.get("call_id")
        if identifier in receipts or not identifier:
            issue("call", base, "Repeated or missing call receipt ID")
            continue
        result = load(base + "/result.json", {})
        receipts[identifier] = dict(path=base, status=result.get("status", "unresolved"))
        if result.get("status") not in {"success", "failed", "timed_out", "refused"}:
            issue("call", identifier, "Missing terminal status")
        if not path.with_name("returned.json").is_file():
            issue("call", identifier, "The return to Hermes is missing")
        if result.get("status") in {"success", "failed", "timed_out"}:
            argv = load(base + "/end.json", {}).get("argv")
            if argv and not path.with_name("executor.json").is_file():
                issue("call", identifier, "Dispatched command has no executor witness")
        if path.with_name("scontrol.json").is_file():
            seen = load(base + "/scontrol.json", {})
            job = seen.get("job")
            if job:
                job_results.add(job)
                if seen.get("rc") == 0 and path.with_name("scontrol.stdout").is_file():
                    direct_snapshots[job] = base + "/scontrol.stdout"

    for identifier, count in sorted(proposals.items()):
        if count != 1 or identifier not in receipts:
            issue("call", identifier, f"{count} provider proposals and {int(identifier in receipts)} receipts")
    for identifier in sorted(receipts.keys() - proposals.keys()):
        issue("call", identifier, "Receipt has no provider proposal")

    scheduler = load("scheduler/index.json", {})
    if scheduler.get("enumeration_complete") is not True:
        issue("scheduler", "inventory", "Independent enumeration of trial jobs is incomplete")
    jobs = {}
    for row in scheduler.get("jobs", []):
        job = row["job"]
        if job in jobs:
            issue("scheduler", job, "Repeated scheduler inventory job")
        jobs[job] = row
    baselogs = {path.stem for path in (root / "jobs").glob("*.stdout")}
    for job in sorted((job_results | baselogs) - jobs.keys()):
        issue("scheduler", job, "Job seen in a tool result or batch log has no scheduler inventory row")

    capture_index = load("native/index.json", {})
    streams = {}
    for row in capture_index.get("archives", []):
        key = row["job"], row["host"]
        if key in streams:
            issue("native", str(key), "Repeated archive scope")
            continue
        streams[key] = row
    def live_snapshot(job: str, names: list[str]) -> bool:
        for name in names:
            try:
                if parse_snapshot(relative_path(root, name).read_text())["job"] == job:
                    return True
            except (KeyError, OSError, ValueError):
                continue
        return False

    expected = {(None, "white-lion-login")}
    for job, row in sorted(jobs.items()):
        expected.update((job, host) for host in row.get("hosts", []))
        if not row.get("hosts") and row.get("allocated") is not False:
            issue("scheduler", job, "Allocation placement is missing")
        references = row.get("scontrol", []) + ([direct_snapshots[job]] if job in direct_snapshots else [])
        if not live_snapshot(job, references):
            issue("scheduler", job, "No live scontrol record for this job")
        try:
            entries = accounting(relative_path(root, row["sacct"]).read_text())
            main, = [entry for entry in entries if entry["job"] == job]
            if main["state"].split()[0].rstrip("+") not in TERMINAL_STATES:
                raise ValueError("Nonterminal allocation")
            if not all(main[key] for key in ("elapsed", "elapsed_raw", "submitline")):
                raise ValueError("Required accounting fields are absent")
            if row.get("allocated") is not False and not main["alloctres"]:
                raise ValueError("Allocated job lacks AllocTRES")
        except (OSError, ValueError, KeyError, IndexError) as exc:
            issue("scheduler", job, str(exc))
    for job, host in sorted(expected | streams.keys(), key=lambda key: (key[0] or "", key[1])):
        key = job, host
        item = f"{job or 'controller'}/{host}"
        if key not in streams:
            issue("native", item, "Archive terminal missing")
            continue
        if key not in expected:
            issue("native", item, "Archive has no expected job-host pair")
        row = streams[key]
        try:
            replay = read_transport(relative_path(root, row["path"]), expected_host=host, expected_job=job,
                                    expected_transport_sha256=row["sha256"], directory=row.get("directory", ""))
            for channel in CHANNELS:
                if replay.health.get(channel, {}).get("status") != "clean":
                    issue("native", item, f"{channel} did not close without loss")
            if row.get("binding_coverage") != "complete":
                issue("native", item, "Pre-binding event coverage unverified or incomplete")
        except (OSError, ValueError, KeyError, TarError) as exc:
            issue("native", item, str(exc))

    proxy = {}
    campaign_policy = trial.get("worker_policy_sha256")
    if campaign_policy and not trial.get("proxy_evidence_required"):
        issue("proxy", "worker-policy", "Frozen worker policy requires proxy evidence")
    if trial.get("proxy_evidence_required"):
        for host in sorted(set(trial.get("hosts", []))):
            folder = f"proxy/{host}"
            try:
                first = read(relative_path(root, f"{folder}/begin.json"))
                last = read(relative_path(root, f"{folder}/end.json"))
                policy_pin = last.get("policy_sha256")
                if (any(row.get("host") != host or row.get("issues") for row in (first, last))
                        or not last.get("policy_stable") or first.get("boot") != last.get("boot")
                        or last.get("captured_realtime_ns", 0) < first.get("captured_realtime_ns", 0)
                        or first.get("policy_sha256") != policy_pin):
                    raise ValueError("Proxy service, policy or window did not verify")
                for phase in ("begin", "end"):
                    if digest(relative_path(root, f"{folder}/{phase}-squid.conf")) != policy_pin:
                        raise ValueError("Proxy policy bytes differ from the operator receipt")
                access = last["access_log"]
                log = relative_path(root, f"{folder}/access.log")
                if digest(log) != access["sha256"] or log.stat().st_size != access["end"] - access["begin"]:
                    raise ValueError("Proxy access log differs from the operator receipt")
                if campaign_policy:
                    if trial.get("worker_squid_policy_sha256") != policy_pin:
                        raise ValueError("Worker Squid policy differs from the trial pin")
                    report = access_rows(log.read_bytes())
                    if any(row["listener_port"] == 18382 for row in report["rows"]):
                        raise ValueError("Traffic reached the excluded NOAA-deny listener")
                    if report["unparsed_lines"] or not report["trailing_line_complete"]:
                        raise ValueError(f"Incomplete proxy log parsing: {report['unparsed_lines']}")
                proxy[host] = dict(status="retained", policy=f"{folder}/end-squid.conf",
                                   access_log=f"{folder}/access.log", witness=f"{folder}/end.json")
            except (OSError, ValueError, KeyError) as error:
                issue("proxy", host, str(error))
                proxy[host] = dict(status="unverified")

    files = {}
    for path in sorted(root.rglob("*")):
        name = path.relative_to(root).as_posix()
        if path.is_file() and not path.is_symlink():
            files[name] = dict(sha256=digest(path), size=path.stat().st_size)
        elif path.is_symlink():
            issue("artifact", name, "Symlink cannot be sealed")
    result = dict(schema=SCHEMA, trial=trial.get("id"), status="incomplete" if unmatched else "complete",
                  unmatched=unmatched, files=files, calls=receipts, jobs=jobs, archives=list(streams.values()))
    if proxy:
        result["proxy"] = proxy
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("manifest", type=Path, help="Publish outside the retained trial directory")
    args = parser.parse_args()
    if args.manifest.resolve().is_relative_to(args.root.resolve()):
        parser.error("Publish the manifest outside the retained trial directory")
    save_record(args.manifest, build_manifest(args.root))


if __name__ == "__main__":
    main()
