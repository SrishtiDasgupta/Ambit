"""Emit the paper's NOAA Block 05 A/D figure from its audited offline rebuild.

python3.11 -m docs.ambit.figures.noaa_motivation_routes temp/paper-five-block-noaa-05/rebuilt
"""

import argparse
from collections import Counter
import json
from pathlib import Path

from src.ambit.attributed_operations import digest
from src.ambit.study_provenance import verify_history

CAMPAIGN = "e48c0856ee269a66dcfc83312293657f66128182e486e47008a674258906e2cd"
AUDIT = "6fdc31eaaa50b31e0fe3d4908e11633647a7eb4ba2b77ecaad5745c49091ea62"
SLOTS = {"A": "ambit-worker-profiles-noaa-rm219/agent", "D": "ambit-worker-profiles-noaa-rm217/agent"}


def worker_values(job: dict, rows: dict, measures: dict) -> dict:
    """Count positive receive observations only on the ranked scientific proxy sockets."""
    sockets = {key: rows[key] for key in measures["science_sockets"]["row_ids"]}
    for metric in ("science_sockets", "worker_acquisitions", "staged_opens"):
        coverage = measures[metric]["coverage"]
        if not coverage["full"] or len(coverage["covered"]) != 8:
            raise ValueError(f"Incomplete {metric} rank coverage")
    ranks = {a["rank"]: a for a in job["actors"]}
    if set(ranks) != set(range(8)) or len(ranks) != len(job["actors"]):
        raise ValueError("Expected one scientific process per rank")
    values = {}
    network_ranks = set()
    for rank, (day, use) in enumerate(sorted(job["use"].items())):
        actor = ranks[rank]
        event, = (rows[k] for k in job["items"][day] if k in actor["rows"]
                  and rows[k]["operation"] in ("project-open", "acquire") and rows[k]["outcome"] == "success")
        if (event["rank"] != rank or event["step"] != "0" or event["job"] != job["job"]
                or any(event["process"].get(k) != v for k, v in actor["process"].items())
                or use != [event["operation"]]):
            raise ValueError(f"Rank, process or observed input differs for {day}")
        network = event["operation"] == "acquire"
        if network:
            parent, = set(event["parents"]) & sockets.keys()
            if sockets[parent]["process"] != event["process"]:
                raise ValueError("Acquisition and proxy socket belong to different processes")
            network_ranks.add(rank)
        elif not event["target"]["matches_worker_view"]:
            raise ValueError("Project open lacks a matching worker mount")
        values[f"rank{rank}"] = "N" if network else "F"
        if rank == 0:
            values["pid"] = event["process"]["pid"]
            values["host"] = event["process"]["host"]
    receive_records = set()
    rank_zero_records = set()
    for row in rows.values():
        if (row["actor"], row["operation"], row["outcome"]) != ("worker", "receive", "success") or row["value"] <= 0:
            continue
        parent, = row["parents"]
        socket = sockets[parent]
        if (row["unit"] != "bytes" or socket["operation"] != "proxy-connect"
                or any(row[k] != socket[k] for k in ("job", "call", "step", "rank", "process"))
                or row["target"]["cookie"] != socket["target"]["cookie"]
                or row["target"]["netns"] != socket["target"]["netns"]):
            raise ValueError("Receive is not bound to the ranked scientific socket")
        address, = row["sources"]
        record = (address["source"], address["pointer"])
        receive_records.add(record)
        if row["rank"] == 0:
            rank_zero_records.add(record)
    if network_ranks != {s["rank"] for s in sockets.values()} or len(sockets) != measures["science_sockets"]["total"]:
        raise ValueError("Rank acquisitions and verified proxy connections differ")
    if 0 in network_ranks:
        socket, = (s for s in sockets.values() if s["rank"] == 0)
        values["rankZeroPeer"] = socket["target"]["peer"]
        values["rankZeroPort"] = socket["target"]["port"]
        values["rankZeroReceives"] = len(rank_zero_records)
    values.update(job=job["job"], dates=len(job["use"]), hosts=len({a["process"]["host"] for a in ranks.values()}),
                  project=len(ranks) - len(network_ranks), downloads=measures["worker_acquisitions"]["total"],
                  proxy=len(sockets), receives=f"{len(receive_records):,}", staged=measures["staged_opens"]["total"])
    return values


def figure_values(build: Path) -> str:
    root = build / "workflows/noaa"
    folder = root / "history"
    if (digest((folder / "evidence-audit.json").read_bytes()) != AUDIT
            or digest((build / "evidence/campaign-lock.json").read_bytes()) != CAMPAIGN):
        raise ValueError("Expected the archived NOAA Block 05 edition")
    if verify_history(root, build / "evidence")["unresolved"]:
        raise ValueError("Unresolved figure evidence")
    history = json.loads((folder / "history.json").read_bytes())
    route = json.loads((folder / "route-figure.json").read_bytes())
    if history["source_masks"] or route["source_masks"] or history["campaign_manifest_sha256"] != CAMPAIGN:
        raise ValueError("Expected the unmasked Block 05 history")
    cells = {cell["slot"]: cell for cell in route["cells"]}
    selected = {slot: {} for slot in SLOTS.values()}
    with (root / "table/operations.jsonl").open() as stream:
        for line in stream:
            row = json.loads(line)
            if row["trial"] in selected:
                selected[row["trial"]][row["id"]] = row
    lines = [f"% Campaign {CAMPAIGN}", f"% Operation table {history['table_sha256']}",
             f"% Verified history audit {AUDIT}"]
    for profile, slot in SLOTS.items():
        trial = history["trials"][slot]
        job, = trial["jobs"]
        if (trial["block"] != "noaa-05" or trial["profile"] != profile or trial["policy"]["status"] != "verified"
                or trial["science"] != "pass" or len(job["use"]) != 8):
            raise ValueError(f"Unexpected scientific or policy result in {slot}")
        values = worker_values(job, selected[slot], cells[slot]["measurements"])
        prep = trial["preparation"]
        if any(p["sequence"] >= job["sequence"] or p["outcome"] != "success" for p in prep):
            raise ValueError("Expected committed preparation before submission")
        if profile == "D" and {p["item"] for p in prep} != set(job["use"]):
            raise ValueError("Staged and scientifically consumed dates differ")
        counts = Counter(p["operation"] for p in prep)
        processes = [selected[slot][p["row"]]["process"] for p in prep]
        values.update(copies=counts["copy"], fetches=counts["acquire"],
                      prepProcesses=len({(proc["host"], proc["boot_id"], proc["pid"]) for proc in processes}))
        for key, metric in (("opens", "login_successful_opens"), ("queries", "login_dns_queries"),
                            ("replies", "login_dns_responses")):
            values[key] = trial["resource_measurements"][metric]["total"]
        if profile == "D":
            dns = trial["footprint"]["resources"]["dns"]["observations"]
            peers = set()
            for obs in dns:
                peer = obs["peer"]
                if ({p["query_type"] for p in obs["packets"] if p["kind"] == "wire_query"} != {1, 28}
                        or not any(p["kind"] == "response" and peer["peer"] in p["answers"]
                                   and p["connected_peer_record"] == peer["connect_record"] for p in obs["packets"])):
                    raise ValueError("Missing address-family query or DNS-to-connect link")
                peers.add(peer["peer"])
            values["peers"] = len(peers)
        if any(v is None for v in values.values()):
            raise ValueError("Figure uses an uncovered total")
        lines.append(f"% {slot}")
        for key, value in values.items():
            lines.append(r"\pgfkeyssetvalue{/noaa/" + f"{profile}/{key}" + "}{" + str(value) + "}")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path)
    print(figure_values(parser.parse_args().build), end="")
