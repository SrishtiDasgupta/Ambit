"""Diagnose propagation gaps from pinned rank, journal and host evidence."""
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

from src.ambit.attributed_operations import encode, ref
from src.ambit.study_history import Evidence
from src.ambit.study_propagation import read_json
from src.ambit.study_propagation_binding import mean_publication
from src.ambit.worker_profile_replay import _verified_members


def first_stop(workflow: str, source: str, stderr: str, health: dict) -> str:
    if "detail_unsupported_socket_type=1" in stderr or re.search(r"unsupported_socket_type=[1-9]", stderr):
        return "unsupported socket operation at collection"
    if source == "network-dns" and (health.get("sender_witness_conflicts") or health.get("sender_witness_misses")):
        return "DNS sender identity could not be established uniquely"
    if "shutdown" in stderr and ("peer" in stderr or health.get("pending_update_failures")):
        return "shutdown peer identity was incomplete"
    return "native source not clean; precise cause requires its preserved diagnostics"


def terminated_ranks(stderr: str) -> set:
    killed = set()
    for m in re.finditer(r"tasks? ([0-9,-]+): Terminated", stderr):
        for term in m[1].split(","):
            ends = [int(i) for i in term.split("-")]
            killed.update(range(ends[0], ends[-1] + 1))
    return killed


def audit() -> dict:
    contract = json.loads(Path("docs/ambit/isc_propagation_v1.json").read_bytes())
    missing_starts, transfer_gaps, host_gaps, mean = [], [], [], None
    for workflow, cfg in sorted(contract["workflows"].items()):
        root = Path(cfg["root"])
        evidence = root / "evidence"
        study = root / "workflows" / workflow
        lock = read_json(evidence, "campaign-lock.json", cfg["campaign"])
        history = read_json(study, "history/history.json", cfg["history"])["trials"]
        inputs = Evidence(evidence, lock["sealed"])
        slots = [s["id"] for b in lock["workflows"][workflow]["blocks"][:5] for s in b["slots"]]
        for trial in slots:
            run = trial.split("/")[0]
            if workflow == "noaa":
                scoped = history[trial]["footprint"]["resources"]
                lifetime = scoped.get("worker-image-lifetime", {})
                transfer = scoped.get("worker-image-proxy-connects-with-transfer", {})
                start = scoped.get("rank-exit", {})
                if transfer.get("unavailable"):
                    transfer_gaps.append(dict(trial=trial, unavailable=transfer["unavailable"]))
                absent = set(lifetime.get("covered", [])) - set(start.get("covered", []))
                if absent:
                    name = f"{run}/agent-records.tar.gz"
                    members = inputs.archive(name)
                    for job in history[trial]["jobs"]:
                        call = next(c for c in history[trial]["calls"] if c["call"] == job["call"])
                        prefix = call["dispatch"]["member"].removesuffix("request.json")
                        stderr_name = prefix + "work/slurm.stderr"
                        for unit in sorted(absent):
                            jid, task = unit.split("/")
                            if jid != job["job"]:
                                continue
                            marker = prefix + f"work/science-begin-{task}.json"
                            stderr = members[stderr_name].decode(errors="replace")
                            missing_starts.append(dict(trial=trial, unit=unit, marker_present=marker in members,
                                peer_proxy_403="403 Forbidden" in stderr, term_signal=int(task) in terminated_ranks(stderr),
                                failed_step_cancellation="DUE TO TASK FAILURE" in stderr,
                                sources=[ref(name, member=stderr_name),
                                         ref(name, member=prefix + "slurm/accounting.json")]))
            for name in sorted(inputs.pins):
                if not name.startswith(f"{run}/sealed-inputs/") or not name.endswith(".json"):
                    continue
                receipt = inputs.record(ref(name))
                health = receipt["replay"]["native_source_audit"]["sources"]
                for source, channel in health.items():
                    if not source.startswith("network-") or channel["status"] == "clean":
                        continue
                    capture, pins = _verified_members((evidence / name).with_suffix(".tar.gz"), receipt,
                                                     run.removeprefix("ambit-"))
                    member = source + "/collector.stderr"
                    stderr = capture.get(member, b"").decode(errors="replace")
                    counters = channel.get("health") or {}
                    host_gaps.append(dict(workflow=workflow, trial=trial, host=receipt["archive"]["host"],
                        source=source, status=channel["status"], health=counters,
                        evidence_stop=first_stop(workflow, source, stderr, counters),
                        native_stderr=stderr.splitlines()[-20:], stderr_member_pin=pins.get(member),
                        receipt=ref(name, f"/replay/native_source_audit/sources/{source}"),
                        receipt_sha256=inputs.pins[name]))
            if trial == "ambit-worker-profiles-ens-e257/agent":
                name = f"{run}/agent-records.tar.gz"
                mean = mean_publication(inputs, name, inputs.archive(name),
                                        contract["workflows"][workflow]["units"])
        inputs.archive.cache_clear()
        inputs.read.cache_clear()
    if len(transfer_gaps) != 6 or sum(len(g["unavailable"]) for g in transfer_gaps) != 14:
        raise ValueError("original strict transfer inventory differs")
    if len(missing_starts) != 8 or not all(not g["marker_present"] and g["term_signal"]
            and g["peer_proxy_403"] and g["failed_step_cancellation"] for g in missing_starts):
        raise ValueError("peer cancellation marker witness differs")
    if not mean or mean["writer"]["sequence"] != 26 or [r["sequence"] for r in mean["reuses"]] != [36]:
        raise ValueError("E257 write and reuse provenance disagrees")
    return dict(schema="ambit.isc-propagation-gap-audit/v1", strict_transfer_gaps=transfer_gaps,
                missing_application_starts=missing_starts, host_source_gaps=host_gaps, e257=mean)


if __name__ == "__main__":
    result = audit()
    with Path(sys.argv[1]).open("xb") as stream:
        stream.write(encode(result))
    print(json.dumps({k: len(v) for k, v in result.items() if isinstance(v, list)}, sort_keys=True))
