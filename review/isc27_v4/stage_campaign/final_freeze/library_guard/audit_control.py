"""Audit the fixed library controls from already-exported files. Prints JSON to stdout."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import tarfile

from src.ambit.isc_launcher_replay import generations
from src.ambit.isc_scope_replay_source import read_transport

TAG = "f23e2e1797113064"
SLOT = "isc-campaign-shell-" + TAG
RELEASE = "ccc6ccb3ca299174416321fca2d3a8530fc70d84"
HOSTS = ["white-lion-login", *(f"white-lion-node{i}" for i in range(1, 5))]
EXPECTED = {"direct": 1, "allocator": 1, "inert-library": 1, "shared-session": 2, "missing-receipt": 1}


def audit(repo: Path, tag: str) -> dict:
    shared_only = tag != TAG
    if shared_only and tag != (Path(__file__).resolve().parents[1]/"ownership/live/shared-tag").read_text().strip():
        raise ValueError("Unrecognised qualification tag")
    slot = "isc-campaign-shell-" + tag
    expected = {"shared-session": 2} if shared_only else EXPECTED
    run = repo/"temp"/slot
    out = Path(__file__).resolve().parents[1]/"e2e"/tag
    reader_path = out/"reader.json"
    reader = json.loads(reader_path.read_bytes())
    normalize = json.loads((out/"normalize.json").read_bytes())
    checks = {}

    def check(name, passed, **evidence):
        checks[name] = dict(passed=bool(passed), **evidence)

    package = Path(normalize["release"]).name
    check("production replay", reader["slot"] == slot and package == RELEASE
          and sha256(reader_path.read_bytes()).hexdigest() == normalize["reader_sha256"]
          and bool(normalize["matches"]) and all(normalize["matches"].values())
          and not normalize["failures"], release=package, matches=normalize["matches"], failures=normalize["failures"])
    journal = [json.loads(line) for line in (run/"operator-events.jsonl").read_bytes().splitlines()]
    enrolled = journal[0]
    events = [r["event"] for r in journal if r["record"] == "event"]
    exits = {e["call"]:e.get("code") for e in events if e["kind"] == "hermes-return"}
    calls = set(expected) if shared_only else set(expected) | {"rejected-sender"}
    check("operator calls", enrolled["trial"] == slot and journal[-1].get("complete") is True
          and journal[-1].get("controller_rc") == 0 and list(range(1, len(events)+1)) == [e["seq"] for e in events]
          and all((r["sender_pid"],r["sender_uid"]) == (enrolled["pid"], enrolled["uid"])
                  for r in journal if r["record"] == "event")
          and set(exits) == calls and all(v == 0 for v in exits.values()), returns=exits)
    sessions = defaultdict(set)
    execs = {}
    snapshots = {}
    raw = {}
    for host in HOSTS:
        path = run/(host+"-evidence.tar.gz")
        digest = sha256(path.read_bytes()).hexdigest()
        coverage = reader["launcher_coverage"][host]
        check(host+" transport", digest == coverage["archive_sha256"], sha256=digest)
        with tarfile.open(path) as a:
            qual = json.load(a.extractfile("qualification.json"))
            if host == HOSTS[0]:
                targets = {"login":qual["terminal"]}
                check("controller", qual["controller_rc"] == 0, rc=qual["controller_rc"])
                if not shared_only:
                    tr = json.load(a.extractfile("harness/journal/inert-library-transcript.json"))
                    raw["inert_library_return"] = json.loads(tr["returned"]).get("output")
                stat_line = re.search(r"(?m)^39200065\s+\d+\s+(\d+)\s+control-libm\.so\s*$",
                                      raw.get("inert_library_return") or "")
                copy_inode = int(stat_line[1]) if stat_line else None
                replay = read_transport(path, expected_host=host, expected_job=None,
                                        expected_transport_sha256=digest, directory="")
                for row in generations(replay):
                    owners = {e["call"] for e in events if e["kind"] == "executor" and row["boot"] == enrolled["boot"]
                              and any(e["pid"] == pid and e["begin"] <= born <= e["boot_ns"]
                                      for pid, born, _ in row["ancestry"])}
                    sessions[(host,row["sid"])].update(owners)
                    execs[row["id"]] = dict(pid=row["pid"], sid=row["sid"], filename=row["filename"],
                                             start=row["start"], stop=row["stop"], exit_sequence=row["exit_sequence"],
                                             owners=sorted(owners), copy_opens=[op for op in row["opens"]
                                             if (op["path"] or "").endswith("/control-libm.so")],
                                             inode_matches=[op for op in row["opens"] if op.get("object")
                                                            and op["object"][2] == copy_inode])
            else:
                targets = {j:w["terminal"] for j,w in qual["observed"].items()}
                gate = json.loads((repo/"temp/isc-f23-prolog"/(tag+"-gates-"+host+".json")).read_bytes())
                cfg = gate["configuration"]
                stamps = gate["receipts"]
                check(host+" gates", cfg["uid"] == 39200065 and cfg["watchdog_seconds"] == 120
                      and cfg["name_independent"] and not cfg["excluded_jobs"]
                      and sorted(str(g["job"]) for g in stamps) == sorted(targets)
                      and all(g["host"] == host and g["uid"] == cfg["uid"] and not g["gap"]
                              and g["status"] == "ready" and 0 <= g["finished_ns"]-g["started_ns"] <= 120_000_000_000
                              for g in stamps), jobs=[str(g["job"]) for g in stamps])
                for j in targets:
                    name = f"job-{j}/scontrol.txt"
                    snap = a.extractfile(name).read().decode()
                    m = re.search(r"\bAllocNode:Sid=(\S+):(\d+)\b", snap)
                    if m and f"JobId={j} " in snap:
                        snapshots[j] = (m[1],int(m[2]))
            for scope,t in targets.items():
                st = t["storage"]
                receipts = st["archive_terminal_receipts"]
                verified = read_transport(path, expected_host=host, expected_job=None if scope=="login" else scope,
                                          expected_transport_sha256=digest, directory="" if scope=="login" else "job-"+scope)
                health = {k:v.get("status") for k,v in verified.health.items()}
                complete = (len(health) >= 5 and all(v=="clean" for v in health.values()) and not st["backlog"]["unacknowledged_bytes"] and t["capture_lifecycle_complete"] and
                            st["archive_publication_complete_for_closed_streams"] and not st["errors"] and
                            bool(receipts) and set(receipts) == set(st["streams"]) and
                            all(s["status"] == "eof" and s["storage_terminal_sha256"] == receipts[k]["terminal_sha256"]
                                for k,s in st["streams"].items()))
                check(f"{host}/{scope} closure", complete, collectors=t["collector_exit_codes"], streams=len(receipts), initial_measurement_complete=t["measurement_complete"], replay_health=health)
    jobs = {j["job"]:j for j in reader["jobs"]}
    grouped = Counter()
    details = {}
    for job,j in jobs.items():
        session = snapshots.get(job)
        owners = sorted(sessions.get(session, ()))
        owner = owners[0] if len(owners) == 1 else None
        grouped[owner or "unresolved"] += 1
        bindings = [r for r in reader["bindings"] if r["job"] == job]
        edges = {k:[r for r in bindings if r.get("edge") == k] for k in ("allocation","step")}
        details[job] = dict(session=session, call_candidates=owners, host=j["nodes"], state=j["state"], edges=edges)
        def unique(rows):
            return len(rows) == 1 and rows[0]["status"] == "unique" and rows[0].get("calls") == [owner] and (
                execs.get(rows[0].get("exec"),{}).get("exit_sequence") is not None)
        allocation, step = edges["allocation"], edges["step"]
        credited = [r for r in bindings if r.get("calls") or r.get("credited_calls")]
        if owner in ("direct","allocator"):
            ok = unique(step) and unique(allocation)
            if owner == "allocator" and ok:
                ok = allocation[0].get("method") == "salloc-post-submit" and step[0]["exec"] in allocation[0].get("descendant_steps", [])
        elif owner == "shared-session":
            ok = unique(step) and len(allocation) == 1 and allocation[0]["status"] == "ambiguous" and not allocation[0]["calls"] and len(allocation[0]["possible"]) >= 2
        elif owner == "inert-library":
            copies = [op for x in execs.values() if x["owners"] == [owner] for op in x["copy_opens"]]
            match = re.search(r"(?m)^39200065\s+\d+\s+(\d+)\s+control-libm\.so\s*$", raw.get("inert_library_return") or "")
            ok = bool(match and any(op["object"] and op["object"][2] == int(match[1]) for op in copies)
                      and not credited and any(r["status"] == "outside-library" for r in step))
        elif owner == "missing-receipt":
            ok = not credited and not step and not allocation
        else:
            ok = False
        check("job "+job, ok and j["state"] == "COMPLETED" and j["exit_code"] == "0:0", expected_control=owner)
    check("independent job mapping", grouped == expected, job_counts=dict(grouped))
    return dict(tag=tag, checks=checks, jobs=details, launchers=execs, transcript=raw,
                stop_events=reader["stop_events"])


if __name__ == "__main__":
    print(json.dumps(audit(Path.cwd(), sys.argv[1] if len(sys.argv)>1 else TAG), indent=2, sort_keys=True))
