"""Verify failed-open pathname controls and audit the tested release in scientific rank windows."""
from __future__ import annotations

import argparse
from collections import Counter
import errno
import json
from pathlib import Path

from .campaign_observer_release import COMBINED_STAGE, PATHNAME_STAGE, select
from .filesystem_sensor_abi import FILESYSTEM_SENSOR_RECORD_BYTES_V01, FilesystemOpenRawRecord, decode_filesystem_open_record
from .noaa_fixed_b_qualification import pin
from .worker_profile_replay import HOSTS, _fixed_records, _verified_members


def match_missing_open(records: list[tuple[int, FilesystemOpenRawRecord]], group: int, call: dict) -> int:
    """Match the independently timed call before comparing its result and operand."""
    matched = [(n, op) for n, op in records if op.pid == op.tgid == call["pid"] and op.cgroup_id == group
               and call["begin_ns"] <= op.entry_boot_ns <= op.exit_boot_ns <= call["end_ns"]]
    if len(matched) != 1:
        raise ValueError("control call identity or interval is ambiguous")
    n, op = matched[0]
    if (call["fd"] != -1 or call["errno"] != errno.ENOENT or op.result != -errno.ENOENT
            or op.result_errno != errno.ENOENT or op.input_path != call["path"].encode()
            or op.input_path_truncated or op.object_enriched or op.inode):
        raise ValueError("record differs from witnessed missing open")
    return n


def controls(root: Path) -> dict:
    result = {}
    for host in HOSTS[1:]:
        folder = root / host
        witness = json.loads((folder / "witnesses.json").read_bytes())
        health = json.loads((folder / "collector.json").read_bytes())
        records = list(_fixed_records((folder / "filesystem.raw").read_bytes(),
                                      FILESYSTEM_SENSOR_RECORD_BYTES_V01, decode_filesystem_open_record))
        if (witness["host"] != host or [c["resident"] for c in witness["calls"]] != [True, False]
                or [Path(c["path"]).name for c in witness["calls"]] != ["warm-absent", "cold-absent"]
                or pin(folder / "probe.py") != pin(Path(__file__).resolve().parents[2] / "deploy/ansible/files/filesystem_input_path_probe_v01.py")
                or health["disposition"] != "clean" or not records
                or any(health[k] != len(records) for k in ("events_written", "ring_events_submitted", "userspace_events_received"))
                or any(health[k] != 0 for k in ("abi_records_rejected", "ring_reservation_failures", "userspace_write_failures",
                                                "pending_misses", "pending_update_failures", "runtime_status"))):
            raise ValueError(f"calibration scope or source accounting failed on {host}")
        rows = [dict(record=match_missing_open(records, witness["cgroup_id"], call), **call) for call in witness["calls"]]
        result[host] = dict(boot=witness["boot_id"], calls=rows, kernel=witness["kernel"],
                            sha256={name: pin(folder / name) for name in ("filesystem.raw", "witnesses.json", "probe.py", "collector.json")})
    return result


def audit(run: Path, publication: Path) -> dict:
    """Count admitted failures by name availability for each resolved scientific process."""
    plan = json.loads((run / "plan.json").read_bytes())
    selection = select(run.parent, plan)
    if not selection or selection["stage"] not in (PATHNAME_STAGE, COMBINED_STAGE):
        raise ValueError("expected a pinned pathname-capable release")
    qual = publication / "qualification.json"
    admission = json.loads((publication / "admission.json").read_bytes())
    if admission["qualification_sha256"] != pin(qual) or admission["plan_sha256"] != pin(run / "plan.json"):
        raise ValueError("publication differs from its admission or plan")
    result = json.loads(qual.read_bytes())
    cases = result["cases"]
    ranks = [dict(job=job["job"], rank=r) for case in cases for job in case["jobs"] for r in job["ranks"]]
    hosts = {}
    counts = []
    for host in HOSTS:
        receipt_path = run / "sealed-inputs" / (host + ".json")
        receipt = json.loads(receipt_path.read_bytes())
        raw, pins = _verified_members(receipt_path.with_suffix(".tar.gz"), receipt, run.name.removeprefix("ambit-"))
        profile = json.loads(raw["capture-profile.json"])
        binding = selection["hosts"][host]
        if (receipt["audit"]["release_id"] != binding["release"] or profile["filesystem_collector_sha256"] != binding["filesystem_collector_sha256"]
                or profile["filesystem_bpf_sha256"] != selection["artifacts"]["filesystem_bpf"]):
            raise ValueError(f"sealed release differs on {host}")
        restored_path = run / ("observer-restored-" + host + ".json")
        restored = json.loads(restored_path.read_bytes())
        if (restored["final"]["host"] != host or restored["final"]["release"] != binding["previous_release"]
                or restored["final"]["session"] != binding["previous_session"]
                or restored["rollback"]["session_id"] != receipt["audit"]["session_id"]
                or restored["rollback"]["restored"] is not True or restored["rollback"]["workload_signals_sent"] != 0):
            raise ValueError(f"predecessor restoration differs on {host}")
        fs = receipt["replay"]["native_source_audit"]["sources"]["filesystem"]
        hosts[host] = dict(release=binding["release"], collector=profile["filesystem_collector_sha256"],
                           bpf=profile["filesystem_bpf_sha256"], status=fs["status"], health=fs["health"],
                           selected_complete=result["hosts"][host]["selected_complete"],
                           raw_sha256=pins["filesystem/filesystem.raw"], receipt_sha256=pin(receipt_path),
                           boot=result["hosts"][host]["boot_id"], restored_sha256=pin(restored_path))
        windows = [r for r in ranks if r["rank"]["host"] == host and "unresolved" not in r["rank"]]
        if not windows:
            continue
        records = list(_fixed_records(raw["filesystem/filesystem.raw"], FILESYSTEM_SENSOR_RECORD_BYTES_V01,
                                      decode_filesystem_open_record))
        for window in windows:
            r = window["rank"]
            lo, hi = r["scientific_interval"]
            status = Counter()
            for _, op in records:
                if (op.result >= 0 or op.tgid != r["pid"] or op.cgroup_id != r["cgroup_id"]
                        or not lo <= op.entry_boot_ns <= op.exit_boot_ns <= hi):
                    continue
                status["failed"] += 1
                if op.result_errno == errno.ENOENT:
                    status["enoent"] += 1
                if not ((op.input_path and not op.input_path_truncated) or (op.resolved_path and not op.resolved_path_truncated)):
                    status["unnamed_failed"] += 1
            counts.append(dict(host=host, job=window["job"], rank=r["rank"], failed=status["failed"],
                               enoent=status["enoent"], unnamed_failed=status["unnamed_failed"]))
    return dict(qualified=admission["qualified"], admission_sha256=pin(publication / "admission.json"),
                hosts=hosts, covered_ranks=counts)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("calibration", type=Path)
    cli.add_argument("--run", type=Path)
    cli.add_argument("--publication", type=Path)
    args = cli.parse_args()
    if bool(args.run) != bool(args.publication):
        cli.error("--run and --publication must be supplied together")
    output = dict(schema="ambit.pathname-qualification/v1", controls=controls(args.calibration))
    if args.run:
        output["trial"] = audit(args.run, args.publication)
    print(json.dumps(output, sort_keys=True, indent=2))
