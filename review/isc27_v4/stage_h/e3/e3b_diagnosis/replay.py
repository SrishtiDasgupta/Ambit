"""Audit E3b's aggregate failure predicates and retained archive bandwidth witnesses."""
from hashlib import sha256
from pathlib import Path
import gzip
import json

OUT = Path(__file__).parent
REVIEW = OUT.parent / "e3b_open_rate"
F2 = Path("review/isc27_v4/stage_f2/release.json")


def read(path):
    return json.loads(path.read_bytes())


def inspect(row, frozen):
    hosts = {}
    archived = []
    for host, result in row["hosts"].items():
        terminal = result.get("terminal") or {}
        release = result.get("release") or {}
        profile = release.get("capture_profile") or {}
        storage = terminal.get("storage") or {}
        artifacts = release.get("artifacts") or {}
        expected = frozen["native_artifacts_by_canary_host"]
        pinned = expected.get(host, expected["white-lion-node1"])
        cadence = (result.get("cadence") or {}).get("nominal_milliseconds", {})
        stream = storage.get("streams", {}).get("filesystem", {})
        filesystem = storage.get("archive_terminal_receipts", {}).get("filesystem")
        digest_bound_bytes = None
        if filesystem and filesystem["terminal_sha256"] == stream["storage_terminal_sha256"]:
            digest_bound_bytes = stream["bytes_read"] + 8 * stream["records_written"]
        ingest = row.get("native_evidence", {}).get(host, {}).get("archive_ingest", {}).get("filesystem")
        if ingest and ingest["first_commit_mtime_ns"] is not None:
            archived.append(ingest)
        hosts[host] = dict(
            artifact_match=artifacts == pinned, artifact_differences=[key for key in pinned if artifacts.get(key) != pinned[key]],
            filesystem_ring_bytes=profile.get("filesystem_ring_capacity_bytes"),
            nominal_ms=cadence, cadence_match=set(cadence.values()) == {100},
            capture_lifecycle_complete=terminal.get("capture_lifecycle_complete"),
            collector_exit_codes=terminal.get("collector_exit_codes"),
            capture_errors=terminal.get("errors"), storage_errors=storage.get("errors"),
            recording_readers=storage.get("recording_readers"), delivery_workers=storage.get("delivery_workers"),
            after_gate_present=result.get("after") is not None,
            storage_policy={key: profile.get("storage", {}).get(key)
                            for key in ("worker_stop_seconds", "delivery_grace_seconds")},
            observed_filesystem_archive_bytes=digest_bound_bytes,
            filesystem_output_health=terminal.get("filesystem_output_health"),
            num_archive_terminals=len(storage.get("archive_terminal_receipts", {})),
        )
    rate = duration = None
    if len(archived) == len(hosts) and archived:
        duration = (max(item["terminal_mtime_ns"] for item in archived)
                    - min(item["first_commit_mtime_ns"] for item in archived)) / 1e9
        rate = sum(item["accepted_bytes"] for item in archived) / duration / 2**20 if duration > 0 else None
    ordinary = row["ordinary"]
    return dict(job=ordinary["job"], arm=row["slot"], hosts=hosts, expected_nodes=row["nodes"],
                mode=row["mode"], diagnostic_count=len(row["diagnostics"]), diagnostics=row["diagnostics"],
                slurm_error=ordinary.get("slurm.err"), accounting=ordinary.get("accounting"),
                target_fs_source_mib_s=row["nodes"] * 64000 * 680 / 2**20 if row["mode"] == "default" else 0,
                fs_archive_span_mib_s=rate, fs_archive_span_seconds=duration,
                timed_science=ordinary.get("science"))


def main():
    frozen = read(F2)
    receipt = read(REVIEW / "receipt.json")
    rows = []
    for path in sorted((REVIEW / "runs").glob("*.gz")):
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != receipt["files_sha256"][str(path.relative_to(REVIEW))]:
            raise ValueError(f"{path}: evidence pin differs")
        rows.append(inspect(json.loads(gzip.decompress(raw)), frozen))
    failures = {int(row["job"]) for row in rows if row["diagnostics"]}
    if len(rows) != 16 or failures != {15956, 15958, 15961, 15962, 15965}:
        raise ValueError(f"unexpected E3b attempt table: {len(rows)} rows, {sorted(failures)}")
    data = dict(arms=rows, e3b_receipt_sha256=sha256((REVIEW / "receipt.json").read_bytes()).hexdigest(),
                comparison_reference="stage_e/writer node1 DEFAULT 53.3 MiB/s active, 23.0 MiB/s end to end; not a shared-server capacity measurement")
    (OUT / "results.json").write_text(json.dumps(data, sort_keys=True, indent=2) + "\n")


if __name__ == "__main__":
    main()
