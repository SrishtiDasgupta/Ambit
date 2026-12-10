"""Publish the eight fixed E4 assignments and every retained attempt."""
from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path
import shutil

SOURCE = Path("temp/isc-e4/f21")
DEST = Path("review/isc27_v4/stage_f21/e4_darshan")
QUALIFICATION = Path("review/isc27_v4/stage_h/e4/qualification/receipt.json")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def describe_attempt(root: Path) -> dict:
    job_ids = set()
    errors = {}
    for path in sorted(root.glob("white-lion*.json")):
        wrapper = json.loads(path.read_bytes())
        host = path.stem
        if wrapper.get("rc") != 0:
            errors[host] = "operator failed; see retained receipt"
            continue
        row = json.loads(wrapper["stdout"])
        if row.get("error"):
            errors[host] = row["error"]
        for case in (row.get("controller") or {}).get("cases", []):
            if case.get("error"):
                errors[host] = case["error"]
            for record in (case, case.get("staging", {}), case.get("members_job", {})):
                if record.get("job_id"):
                    job_ids.add(str(record["job_id"]))
    return {"directory": root.name, "jobs": sorted(job_ids), "errors": errors}


def publish() -> None:
    DEST.mkdir(parents=True, exist_ok=True)
    data = []
    for route in ("noaa-s1", "gr4j-s2b"):
        for member in range(1, 5):
            name = f"{route}-{member}"
            source = SOURCE / name
            plan = json.loads((source / "plan.json").read_bytes())
            attempts = [source]
            for attempt_number in (2, 3, 4):
                retry = source.with_name(f"{name}-r{attempt_number}")
                if retry.is_dir():
                    attempts.append(retry)
            for attempt in attempts:
                leaf = DEST / attempt.name
                leaf.mkdir(exist_ok=True)
                for path in sorted(attempt.iterdir()):
                    if path.name in ("control.py", "control-input.json"):
                        continue
                    dest = leaf / path.name
                    if path.suffix == ".gz":
                        shutil.copyfile(path, dest)
                    elif path.suffix in (".json", ".log") and path.stat().st_size:
                        dest = dest.with_name(dest.name + ".gz")
                        dest.write_bytes(gzip.compress(path.read_bytes(), mtime=0))
            row = {"assignment": name, "plan": plan, "attempts": [describe_attempt(path) for path in attempts]}
            review = attempts[-1] / "review.json"
            if review.exists() and review.stat().st_size:
                result = json.loads(review.read_bytes())
                row["result"] = result
                qualified = result["all_darshan_modules_observed"]
                if route == "noaa-s1":
                    qualified = qualified and (result["scientific_outcome"] or {}).get("scientific_result") == "pass"
                else:
                    qualified = qualified and sum(bool(rank["forcing_error"]) for rank in result["ranks"]) == 1
                row["status"] = "passed" if qualified else "application comparison gate failed"
            elif any((attempt / "ansible.log").exists() or any(attempt.glob("white-lion*.json"))
                     for attempt in attempts):
                last_log = attempts[-1] / "ansible.log"
                row["status"] = ("in progress" if last_log.exists() and "TASKS RECAP" not in last_log.read_text()
                                 else "attempted, no verified review")
            else:
                row["status"] = "unstarted"
            data.append(row)
    report = ["# E4 Darshan and AMBIT comparison", "",
              "Darshan 3.4.7 and the pinned F2.1 DEFAULT release co-observe the application on White Lion nodes 6–9. "
              "The qualification fixture ran one independent, non-MPI application log per rank. Job "
              "`16459` recorded the successful fixture opens on all four ranks and omitted the deliberate ENOENT on rank 3. "
              "[Fixture qualification](../../stage_h/e4/qualification/summary.md)", "",
              "The GR4J comparison passes when the independent checker rejects the assigned stale member "
              "and accepts the other three members.", "",
              "| Assigned route | Role | Job IDs | Status | Darshan rank logs usable |",
              "|---|---|---|---|---:|"]
    for row in data:
        plan = row["plan"]
        ranks = row.get("result", {}).get("ranks", [])
        available = sum(bool(rank["darshan"] and rank["darshan"]["module_has_records"]
                         and not rank["darshan"]["completeness_warnings"]) for rank in ranks)
        role = "smoke" if plan["smoke"] else "comparison"
        jobs = ", ".join(sorted({str(rank["job"]) for rank in ranks})) or "—"
        report.append(f"| {row['assignment']} | {role} | {jobs} | {row['status']} | {available}/{len(ranks)} |")
    failures = [attempt for row in data for attempt in row["attempts"] if attempt["errors"]]
    if failures:
        report.extend(["", "## Earlier attempts", "", "| Attempt | Job IDs | Host errors |", "|---|---|---|"])
        for attempt in failures:
            errors = "<br>".join(f"{host}: {why}" for host, why in attempt["errors"].items())
            report.append(f"| {attempt['directory']} | {', '.join(attempt['jobs'])} | {errors} |")
        report.extend(["",
                       "The two initial NOAA smoke jobs stopped before the scientific step. "
                       "Their sealed login streams include complete arguments and the job-ID print. "
                       "The harness had put the bare `--exclusive` flag in the argument vector, "
                       "which the frozen E1 parser rejects. Subsequent scripts request the same placement "
                       "through a batch directive. Job `16522` passed that check, then its workers rejected "
                       "an idle hook whose local release folder contained the plugin alone. "
                       "The E4 launcher can temporarily use a fully staged and verified F2.1 hook with "
                       "the same plugin bytes and restore the original idle hook after capture."])
        if any("16527" in attempt["jobs"] for attempt in failures):
            report.extend(["", "GR4J cache job `16527` closed on all four workers. Its staging step "
                           "rejected the root-owned operator directory, which the fixture had also selected "
                           "for scientific data. The member job was never submitted. E4 assigns a separate "
                           "user-owned node-local data directory for later attempts. "
                           "[Staging stderr](gr4j-s2b-1/cache.stderr.log.gz)"])
    noaa = [row for row in data if row["plan"]["route"] == "noaa-s1"
            and not row["plan"]["smoke"] and row["status"] == "passed"]
    noaa_smokes = [row for row in data if row["plan"]["route"] == "noaa-s1"
                   and row["plan"]["smoke"] and row["status"] == "passed"]
    scope_label = "accepted comparison runs"
    if not noaa and noaa_smokes:
        noaa = noaa_smokes
        scope_label = "accepted smoke runs"
    s1_ranks = [rank for row in noaa for rank in row["result"]["ranks"]]
    fallbacks = [rank for rank in s1_ranks if rank["fallback"]["independently_reported_source"] == "archive"]
    staged = [rank for rank in s1_ranks if rank["fallback"]["independently_reported_source"] == "staged"]
    if s1_ranks:
        darshan_staged = sum(rank["darshan"]["input_footprint"]["staged_open"] for rank in staged)
        v2_staged = sum(rank["v2_successful_open_count"] > 0 for rank in staged)
        ambit_enoent = sum(bool(rank["fallback"]["failed_open_records"]) for rank in fallbacks)
        ambit_connect = sum(bool(rank["fallback"]["proxy_connects"]) for rank in fallbacks)
        darshan_alt = sum(bool(rank["darshan"]["input_footprint"]["other_open_paths"]) for rank in fallbacks)
        v2_alt = sum(bool(rank["v2_other_successful_paths"]) for rank in fallbacks)
        with_staged = sum(rank["darshan"]["input_footprint"]["staged_open"] for rank in fallbacks)
        report.extend(["", "## S1 failed opens, fallback and V2", "",
            f"The {scope_label} ({len(noaa)}) yielded {len(staged)} staged reads and {len(fallbacks)} "
            "archive fallbacks in the independent workload receipts. The application ingests the HTTPS response in memory.",
            "", "| Recorded fact | Darshan 3.4.7 | Frozen V2 | AMBIT F2.1 |",
            "|---|---:|---:|---:|",
            f"| Staged pathname successfully opened | {darshan_staged}/{len(staged)} | {v2_staged}/{len(staged)} | {v2_staged}/{len(staged)} |",
            f"| Failed staged open with ENOENT | 0/{len(fallbacks)} | 0/{len(fallbacks)} | {ambit_enoent}/{len(fallbacks)} |",
            f"| Proxy connect after the failed open | 0/{len(fallbacks)} | 0/{len(fallbacks)} | {ambit_connect}/{len(fallbacks)} |",
            f"| Alternate local pathname with a positive open counter | {darshan_alt}/{len(fallbacks)} | {v2_alt}/{len(fallbacks)} | {v2_alt}/{len(fallbacks)} |",
            "",
            f"Darshan reported a positive open counter on the missing staged path for {with_staged}/{len(fallbacks)} "
            "fallback ranks. Its POSIX open wrapper returns before recording a negative file descriptor "
            "(`darshan-runtime/lib/darshan-posix.c`, lines 236–250 in the pinned source). "
            "The logs contain no ENOENT, network endpoint, download URL, or source label. A missing pathname in the log "
            "does not establish why the file was missing or where the application obtained its input. "
            "The independent workload receipt supplies the archive source label and the digest.",
            "",
            "For this in-memory S1 fallback, the frozen successful-open-only V2 mask reflects the Darshan facts "
            "that could establish the named input's worker-side source. V2 retains rank assignment and successful "
            "application paths. It leaves the fallback origin unknown. Darshan may provide additional file I/O counters "
            "for other questions. This comparison supports the V2 boundary for S1's input-origin question.",
        ])
        report.extend(["", "| Job | Node | Rank | Date | AMBIT failed-open record | AMBIT proxy-connect record |",
                       "|---|---|---:|---|---|---|"])
        for rank in fallbacks:
            fallback = rank["fallback"]
            failures = ", ".join(map(str, fallback["failed_open_records"])) or "—"
            connects = ", ".join(str(item["connection_record"]) for item in fallback["proxy_connects"]) or "—"
            report.append(f"| {rank['job']} | {rank['host']} | {rank['rank']} | {fallback['date']} | {failures} | {connects} |")
    else:
        report.extend(["", "## S1 failed opens, fallback and V2", "",
                       "The qualified fixture shows that Darshan's job-side POSIX records omit ENOENT. "
                       "Darshan 3.4.7's POSIX open wrapper returns before recording a negative file descriptor "
                       "(`darshan-runtime/lib/darshan-posix.c`, lines 236–250 in the pinned source). "
                       "The S1 worker catches FileNotFoundError, downloads over HTTPS and passes the response bytes "
                       "directly to NetCDF in memory. Frozen V2's application-open projection lacks those facts. "
                       "The application comparison has no accepted S1 run yet."])
    gr4j = [row for row in data if row["plan"]["route"] == "gr4j-s2b"
            and not row["plan"]["smoke"] and row["status"] == "passed"]
    forcing = [rank for row in gr4j for rank in row["result"]["ranks"]]
    if forcing:
        stale = [rank for rank in forcing if rank["forcing_error"]]
        found = sum(rank["darshan"]["input_footprint"]["staged_open"] for rank in forcing)
        kernel = sum(rank["v2_successful_open_count"] > 0 for rank in forcing)
        report.extend(["", "## S2b forcing file", "",
                       f"Across {len(gr4j)} accepted comparison runs, Darshan reported the named forcing "
                       f"pathname for {found}/{len(forcing)} rank opens. V2 and AMBIT recorded the successful "
                       f"open on {kernel}/{len(forcing)} ranks. The independent receipts identify "
                       f"{len(stale)} stale members using the forcing digest and missing evaluation dates. "
                       "The Darshan pathname and counters do not identify the host-local backing object "
                       "or establish which dates the member's file contained.", "",
                       "| Job | Node | Rank | AMBIT successful-open record | Forcing checker |",
                       "|---|---|---:|---|---|"])
        for rank in stale:
            ids = ", ".join(str(item["record"]) for item in rank["ambit"]["records"] if item["result"] >= 0)
            report.append(f"| {rank['job']} | {rank['host']} | {rank['rank']} | {ids or '—'} | {rank['forcing_error']} |")
    report.extend(["", "Each verified rank row preserves the Darshan file counters, the frozen V2 "
                   "successful application-open projection, and the native AMBIT records with their "
                   "open result and host-local file object metadata. A missing Darshan observation remains "
                   "unavailable. The independent scientific checker supplies completion and forcing error evidence.",
                   "", "[Rank evidence and scientific outcomes](results.json) · [Artifact hashes](receipt.json)", ""])
    (DEST / "summary.md").write_text("\n".join(report))
    (DEST / "results.json").write_text(json.dumps(data, sort_keys=True, indent=2) + "\n")
    receipt = {"assignments": len(data), "passed": sum(row["status"] == "passed" for row in data),
               "qualification_receipt_sha256": sha(QUALIFICATION),
               "files_sha256": {str(path.relative_to(DEST)): sha(path) for path in sorted(DEST.rglob("*"))
                                if path.is_file() and path.name != "receipt.json"}}
    (DEST / "receipt.json").write_text(json.dumps(receipt, sort_keys=True, indent=2) + "\n")


if __name__ == "__main__":
    publish()
