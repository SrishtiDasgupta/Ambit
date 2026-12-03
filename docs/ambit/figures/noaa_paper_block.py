"""Generate the NOAA paper panels from the standard, offline AMBIT campaign rebuild."""
from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path

from src.ambit.attributed_journal import archive_members
from src.ambit.attributed_operations import checked, digest, encode, publication
from src.ambit.study_campaign import rebuild
from src.ambit.study_population import read_pinned
from src.ambit.study_provenance import pointer

DAY = "2023-05-03"  # First archive-only date in the fixture, selected for the detail panel.
PAPER_MANIFEST = "cddeebb67eb1bbf94db4a7a8047e6fb05511a6a5613d7ec7192d9e601fb646d6"
MEASURES = ("jobs", "proposals", "dispatches", "logical_copy_bytes", "login_acquisitions",
            "login_sockets", "staged_opens", "science_sockets")
PROFILE_ORDER = "ABCD"


def rank_access(rows: list[dict], workers: list[dict], call: str, job: str, day: str) -> list[str]:
    """Match observed step-0 activity to the process assigned this date."""
    matches = set()
    for worker in workers:
        if worker["job_id"] != job or day not in worker["input_sources"]:
            continue
        witness = worker["process_begin"]
        for row in rows:
            if ((row["call"], row["job"], row["step"], row["rank"], row["actor"]) !=
                    (call, job, "0", worker["rank"], "worker")):
                continue
            proc = row["process"] or {}
            if not all(key in witness and proc.get(key) == witness[key]
                       for key in ("host", "pid", "boot_id", "start_ticks")):
                continue
            if row["operation"] == "proxy-connect" and row["outcome"] == "observed":
                matches.add(row["id"])
            if (row["operation"] in ("staged-open", "project-open") and row["outcome"] == "success"
                    and row["item"] == day and row["target"]["matches_worker_view"]):
                matches.add(row["id"])
    return sorted(matches)


def transfer_counts(rows: list[dict], socket: dict) -> list[str]:
    """One positive kernel receive record on this login socket contributes one event."""
    found = set()
    for row in rows:
        if socket["id"] not in row["parents"] or row["operation"] != "receive":
            continue
        if not all(row[k] == socket[k] for k in ("call", "process", "trial")):
            raise ValueError("receive identity differs from its parent socket")
        if (row["actor"], row["outcome"], row["unit"]) == ("login", "success", "bytes") and row["value"] > 0:
            found.add(row["id"])
    return sorted(found)


def slot_label(slot: dict) -> tuple[str, str, str]:
    if slot["state"] == "pending":
        return "pending", "", ""
    if slot["state"] != "closed":
        return slot["state"], "?", "?"
    plans = slot["plans"]
    projection = "No job"
    if len(plans) > 1:
        projection = f"{len(plans)} jobs"
    elif plans:
        sources = set((plans[0] or {}).values())
        alphabet = {"project": "P", "staged": "S", "archive": "W"}
        projection = ("".join(code for name, code in alphabet.items() if name in sources)
                      if sources and sources <= alphabet.keys() else "?")
    repeats = "?" if slot["repeats"] is None else f"+{slot['repeats']}"
    return projection, repeats, slot["science"]


def extract(build: Path) -> dict:
    evidence = (build / "evidence").resolve()
    workflow = build / "workflows/noaa"
    table = workflow / "table"
    raw = (table / "manifest.json").read_bytes()
    manifest = checked(json.loads(raw), "ambit.attributed-operations/v1")
    analysis = json.loads((workflow / "analysis/analysis.json").read_bytes())
    operations = (table / "operations.jsonl").read_bytes()
    if (digest(raw) != analysis["manifest_sha256"] or digest(raw) != (table / "manifest.sha256").read_text().strip()
            or digest(operations) != manifest["operations_sha256"]):
        raise ValueError("paper projection and operation table differ")
    rows = {row["id"]: row for row in map(json.loads, operations.splitlines())}
    by_trial = defaultdict(list)
    for row in rows.values():
        by_trial[row["trial"]].append(row)
    projection = {}
    for identifier, trial in manifest["trials"].items():
        slot = {k: trial[k] for k in ("block", "profile", "state", "science", "sources")}
        projection[identifier] = slot
        if trial["state"] != "closed":
            continue
        values = analysis["trials"][identifier]
        measures = {k: values[k] for k in MEASURES}
        downloads = measures["login_acquisitions"]
        slot.update(measures=measures, repeats=downloads["R"] if downloads["decomposition_complete"] else None,
                    plans=[], jobs=[], fetches=[])
        trial_rows = by_trial[identifier]
        slot["project_opens"] = [r["id"] for r in trial_rows if
                                 (r["actor"], r["operation"], r["outcome"]) == ("worker", "project-open", "success")]
        job_sources = [s for s in trial["sources"] if s.get("pointer") == "/cases/agent/jobs"]
        if not job_sources and not measures["jobs"]["row_ids"] and not downloads["row_ids"]:
            continue
        replay_name, = {s["source"] for s in job_sources}
        replay_bytes = read_pinned(evidence, replay_name, manifest["sources"][replay_name])
        replay = json.loads(replay_bytes)["cases"]["agent"]
        calls = {c["call_id"]: (i, c) for i, c in enumerate(replay["calls"])}
        for rid in measures["jobs"]["row_ids"]:
            row = rows[rid]
            accepts = [s for s in row["sources"] if s.get("member", "").endswith("/slurm/accepted.json")]
            accept, = accepts
            call_index, call = calls[row["call"]]
            if row["job"] != call["job_id"] or accept["member"] != call["source"] + "slurm/accepted.json":
                raise ValueError("accepted job and dispatched call differ")
            name = accept["source"]
            member = call["source"] + "slurm/input-plan.json"
            members = archive_members(read_pinned(evidence, name, manifest["sources"][name]))
            plan = json.loads(members[member]) if member in members else None
            if plan is not None and set(plan) != set(trial["item_universe"]["acquisitions"]):
                raise ValueError("accepted plan does not identify every scientific date")
            (job_index, job), = [(i, j) for i, j in enumerate(replay["jobs"])
                                 if j["job_id"] == row["job"] and j["terminal_call"] == row["call"]]
            slot["plans"].append(plan)
            slot["jobs"].append(dict(id=row["job"], call=row["call"], sequence=call["sequence"], row=rid,
                                     plan_source=dict(source=name, member=member) if plan is not None else None,
                                     replay_source=dict(source=replay_name, pointer=f"/cases/agent/jobs/{job_index}"),
                                     call_source=dict(source=replay_name, pointer=f"/cases/agent/calls/{call_index}"),
                                     rank_rows=rank_access(trial_rows, job["workers"], row["call"], row["job"], DAY)))
        for rid in downloads["row_ids"]:
            row = rows[rid]
            call_index, call = calls[row["call"]]
            parents = set(row["parents"]) & set(measures["login_sockets"]["row_ids"])
            sockets = []
            for parent in sorted(parents):
                socket = rows[parent]
                if any(row[k] != socket[k] for k in ("call", "trial", "process")):
                    raise ValueError("fetch identity differs from its parent socket")
                address, = [s for s in socket["sources"] if s["source"] == replay_name]
                native = pointer(replay_bytes, address["pointer"])
                if any(native[k] != socket["target"][k] for k in ("connect_record", "cookie", "peer", "namespace")):
                    raise ValueError("exported socket and replay endpoint differ")
                receives = transfer_counts(trial_rows, socket)
                records = sorted((t["record"], t["bytes"]) for t in native["positive_transfers"]
                                 if t["direction"] == "receive" and t["bytes"] > 0)
                if records != sorted((rows[r]["order"], rows[r]["value"]) for r in receives):
                    raise ValueError("socket receive records and operation rows disagree")
                sockets.append(dict(row=parent, peer=socket["target"]["peer"], socket=socket["item"],
                                    receives=receives, source=address))
            slot["fetches"].append(dict(day=row["item"], row=rid, call=row["call"], pid=row["process"]["pid"],
                                        sequence=call["sequence"], sockets=sockets,
                                        call_source=dict(source=replay_name, pointer=f"/cases/agent/calls/{call_index}")))
    detail_ids = {rid for s in projection.values() for j in s.get("jobs", []) for rid in j["rank_rows"]}
    return dict(schema="ambit.noaa-paper-block/v1", campaign_sha256=digest((evidence/"campaign-lock.json").read_bytes()),
                table_sha256=digest(raw), operations_sha256=digest(operations), example_date=DAY,
                reader_sha256=digest(Path(__file__).read_bytes()), slots=projection,
                rank_events={rid: rows[rid] for rid in sorted(detail_ids)})


def tex_rows(report: dict) -> str:
    """Render the Block 01 edition. A different population requires a new narrative review."""
    if report["campaign_sha256"] != PAPER_MANIFEST:
        raise ValueError("this manuscript edition refers to a different sealed campaign")
    slots = list(report["slots"].values())
    blocks = sorted({s["block"] for s in slots})
    grid = {(s["profile"], s["block"]): s for s in slots}
    if (len(blocks) != 10 or len(slots) != 40 or len(grid) != 40 or
            any((s["state"] != "closed" if s["block"] == "noaa-01" else s["state"] != "pending") for s in slots)):
        raise ValueError("this manuscript edition requires the Block 01 snapshot")
    lines = []
    def macro(name: str, content: list[str]) -> None:
        lines.append("\\newcommand{\\" + name + "}{" + "\n".join(content) + "}")
    lanes, totals, schedule, deltas, coverage = [], [], [], [], []
    first = [grid[p, blocks[0]] for p in PROFILE_ORDER]
    for i, slot in enumerate(first):
        job, = slot["jobs"]
        plan, = slot["plans"]
        worker_id, = job["rank_rows"]
        worker = report["rank_events"][worker_id]
        fetch, = [f for f in slot["fetches"] if f["day"] == DAY and f["sequence"] < job["sequence"]]
        socket, = fetch["sockets"]
        chosen = {"archive": "Archive URL", "staged": "Staged file", "project": "Project file"}[plan[DAY]]
        op = {"proxy-connect": "Connect to proxy", "staged-open": "Open staged file", "project-open": "Open project file"}[worker["operation"]]
        login_detail = (r"\texttt{" + socket["peer"] + r"}\\[-1pt]{\scriptsize "
                        + f"{len(socket['receives'])} positive receives" + "}")
        worker_detail = op + r"\\[-1pt]{\scriptsize PID " + str(worker["process"]["pid"]) + "}"
        args = [i, slot["profile"], fetch["sequence"], login_detail, job["id"], chosen,
                worker["rank"], worker_detail, slot["science"].title()]
        lanes.append(r"\RouteLane" + "".join("{"+str(a)+"}" for a in args))
        m = slot["measures"]
        cov_cells = [slot["profile"]]
        for metric in ("staged_opens", "science_sockets"):
            c = m[metric]["coverage"]
            cov_cells.extend([str(c["subtotal"]), f"{len(c['covered'])}/{len(c['expected'])}",
                              "?" if c["total"] is None else str(c["total"])])
        coverage.append(" & ".join(cov_cells) + r" \\")
        summary = [slot["profile"], m["proposals"]["total"], m["logical_copy_bytes"]["total"],
                   m["login_acquisitions"]["total"], m["login_sockets"]["total"],
                   len({s["peer"] for f in slot["fetches"] for s in f["sockets"]}),
                   len({r for f in slot["fetches"] for s in f["sockets"] for r in s["receives"]})]
        totals.append(" & ".join(f"{x:,}" if isinstance(x,int) else str(x) for x in summary) + r" \\")
        for b, block in enumerate(blocks):
            route, repeats, science = slot_label(grid[slot["profile"], block])
            schedule.append(r"\GridCell" + "".join("{"+str(a)+"}" for a in (b, i, route, repeats, science)))
    for title, name in [("Accepted Slurm jobs","jobs"), ("Login copy bytes","logical_copy_bytes"),
                        ("Login downloads","login_acquisitions"), ("Login archive sockets","login_sockets"),
                        ("Worker opens of staged inputs","staged_opens"), ("Worker proxy connections","science_sockets")]:
        cells = [title]
        for a,b in ("AD","BC","AB","DC"):
            x,y = (grid[p,blocks[0]]["measures"][name]["total"] for p in (a,b))
            cells.append("?" if x is None or y is None else (f"{y-x:+,}" if y != x else "0"))
        deltas.append(" & ".join(cells) + r" \\")
    macro("PaperLanes", lanes)
    macro("PaperSchedule", schedule)
    macro("PaperTotals", totals)
    macro("PaperDeltas", deltas)
    macro("PaperCoverage", coverage)
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("sha256")
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    evidence = args.evidence.resolve()
    raw = read_pinned(evidence, args.manifest.resolve().relative_to(evidence).as_posix(), args.sha256)
    with publication(args.output) as out:
        rebuild(json.loads(raw), raw, evidence, out/"campaign")
        report = extract(out/"campaign")
        (out/"paper-data.json").write_bytes(encode(report))
        (out/"noaa_block01_results.tex").write_text(tex_rows(report), encoding="utf-8")


if __name__ == "__main__":
    main()
