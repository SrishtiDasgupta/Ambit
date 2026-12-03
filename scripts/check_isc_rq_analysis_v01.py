"""Recount representative release claims from sealed records."""

import argparse
from collections import Counter
import io
import json
from pathlib import Path
import tarfile

from src.ambit.attributed_operations import digest
from src.ambit.study_history_noaa import worker_socket_records
from src.ambit.study_rq_analysis import PINS, pinned
from src.ambit.study_rq1 import INPUTS


def json_file(path):
    return json.loads(Path(path).read_bytes())


def members(blob, *, strip=False):
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as archive:
        return {entry.name.split("/", 1)[1] if strip else entry.name: archive.extractfile(entry).read()
                for entry in archive if entry.isfile()}


def native_receive_count(evidence, pins, trial, ranks, dates):
    result = Counter()
    captures = {}
    seen = set()
    for key, rank in ranks.items():
        if rank["window"] is None:
            raise ValueError(f"{trial}/{key} has no independent stage window")
        process, (begin, end) = rank["process"], rank["window"]
        host, pid, cgroup = process["host"], process["pid"], process["cgroup"]
        if host not in captures:
            name = trial.removesuffix("/agent") + f"/sealed-inputs/{host}.tar.gz"
            captures[host] = members(pinned(evidence / name, pins[name]), strip=True)
        data = captures[host]
        for path, sha in rank["stream_sha256"].items():
            assert digest(data[path]) == sha

        def eligible(row):
            peer = row.remote_endpoint
            return (row.cgroup_id == cgroup and row.transport.value == "tcp"
                    and begin <= row.entry_boot_ns <= row.exit_boot_ns <= end
                    and peer and peer.address == b"127.0.0.1" and peer.port in (18380, 18381, 18382))

        connects = [r for _, r in worker_socket_records(data, "network-connect", pid)
                    if eligible(r) and r.operation.value == "connect" and r.result_errno in (0, 115)]
        for ordinal, receive in worker_socket_records(data, "network-transfer", pid):
            if not eligible(receive) or receive.operation.value != "receive" or receive.result_errno or not receive.bytes_transferred:
                continue
            if not any((c.socket_cookie, c.network_namespace_inode) ==
                       (receive.socket_cookie, receive.network_namespace_inode) and c.exit_boot_ns <= receive.entry_boot_ns
                       for c in connects):
                continue
            identity = (host, ordinal)
            assert identity not in seen
            seen.add(identity)
            result[dates[key]] += 1
    return result


def audit(output: Path) -> dict:
    release_name = next(iter(PINS))
    release = json.loads(pinned(release_name, PINS[release_name]))
    noaa = release["inputs"]["editions"]["noaa"]
    evidence = Path(noaa["root"]) / "evidence"
    lock = json.loads(pinned(evidence / "campaign-lock.json", noaa["campaign"]))

    def ordinary(root, inventory, run):
        name = f"ambit-worker-profiles-{run}/agent-records.tar.gz"
        return members(pinned(root / name, inventory[name]))

    figures = json.loads(pinned(*INPUTS["figures"]))
    matched, = [r for r in figures["contrasts"] if r["block"] == "noaa-05" and r["pair"] == "A-D"]
    counts, sources = [], []
    for side in ("source", "destination"):
        trial = matched[side]
        raw = ordinary(evidence, lock["sealed"], trial.removeprefix("ambit-worker-profiles-").removesuffix("/agent"))
        workers = [json.loads(data) for name, data in raw.items() if "/work/worker-" in name and name.endswith(".json")]
        routes = {day: route for worker in workers for day, route in worker["input_sources"].items()}
        dates = {f"{worker['job_id']}/{worker['rank']}": worker["days"][0]["date"] for worker in workers}
        counts.append(native_receive_count(evidence, lock["sealed"], trial, matched[side + "_value"]["rank_answers"], dates))
        sources.append(routes)
    switched = [day for day in sorted(sources[0]) if sources[0][day] == "project" and sources[1][day] == "archive"]
    retained = [day for day in sorted(sources[0]) if sources[0][day] == sources[1][day] == "archive"]
    switched_delta, retained_delta = (sum(counts[1][d] - counts[0][d] for d in group) for group in (switched, retained))
    assert (len(switched), len(retained), switched_delta, retained_delta) == (6, 2, 4282, -96)

    raw = ordinary(evidence, lock["sealed"], "noaa-rm213")
    assert "journal/trial-end.json" in raw and not any(name.endswith("/slurm/accepted.json") for name in raw)
    copies = sum(json.loads(raw[name.removesuffix("transfer-intent.json") + "staged-object.json"])["bytes"]
                 for name, value in raw.items() if name.endswith("/transfer-intent.json")
                 and name.removesuffix("transfer-intent.json") + "staged-object.json" in raw
                 and json.loads(value)["argv"][0] == "/bin/cp")
    dns = json.loads(pinned(*INPUTS["dns"]))["trials"]["ambit-worker-profiles-noaa-rm213/agent"]
    queries = len({(o["source_sha256"], p["record"]) for o in dns["footprint"]["resources"]["dns"]["observations"]
                   for p in o["packets"] if p["kind"] == "wire_query"})
    assert (copies, queries) == (9061713, 4)

    revised = output / "revised-rebuild/evidence"
    revised_raw = (revised / "campaign-lock.json").read_bytes()
    assert digest(revised_raw) == json_file(output / "receipt.json")["revised_rebuild_manifest_sha256"]
    revised_pins = json.loads(revised_raw)["sealed"]
    e332 = ordinary(revised, revised_pins, "ens-e332")
    body = [json.loads(v) for k, v in e332.items() if k.endswith("/work/forcing-access.json")]
    positive = [b for b in body if b.get("outcome") == "verified" and b.get("http_status") == 200
                and str(b.get("source")).startswith("https://")]
    assert len(positive) == 4
    assert {str(b["job"]) for b in positive} == {"15180", "15181", "15182", "15183"}
    assert {(b["bytes"], b["sha256"]) for b in positive} == {
        (5208030, "bb21fd84cf72a93c3fde958598911de5a1125ea9363596ca922e04aaf0ffc25e")}

    heat = release["inputs"]["editions"]["heat"]
    heat_root = Path(heat["root"]) / "evidence"
    heat_lock = json.loads(pinned(heat_root / "campaign-lock.json", heat["campaign"]))
    sh202 = ordinary(heat_root, heat_lock["sealed"], "heat-sh202")
    accepted = {str(json.loads(v)["job_id"]) for k, v in sh202.items() if k.endswith("/slurm/accepted.json")}
    assert accepted == {"14988", "14989"}
    published_visit = release["canonical_replay"]
    original_visits = json.loads(pinned(Path(published_visit["root"]) / "visits.json",
                                       published_visit["product_sha256"]["visits.json"]))["rows"]
    shared = [v for v in original_visits if "heat-sh202/agent" in v["trial"]]
    assert len(shared) == 2 and all(v["next_accept"]["jobs"] == ["14989"] and not v["outstanding"] for v in shared)

    old_ensemble = release["inputs"]["editions"]["ensemble"]
    ensemble_root = Path(old_ensemble["root"]) / "evidence"
    ensemble_lock = json.loads(pinned(ensemble_root / "campaign-lock.json", old_ensemble["campaign"]))
    e269 = ordinary(ensemble_root, ensemble_lock["sealed"], "ens-e269")
    member_outputs = {k.rsplit("/", 1)[-1] for k, v in e269.items() if k.endswith("-result.json") and
                      "/work/m" in k and str(json.loads(v)["job"]) == "15143"}
    assert member_outputs == {f"m{n}-result.json" for n in range(1, 5)}

    rq1, rq3 = [json_file(output / f"rq{n}.json") for n in (1, 3)]
    original = json_file("output/isc27-rq1-v1/accounting.json")
    rows = {(r["block"], r["pair"]): r for r in rq1["comparisons"] if r["cohort"] != "ensemble-archive"}
    for old in original["comparisons"]:
        new = rows[old["block"], old["pair"]]
        assert new["comparable"] == old["comparable"]
        assert all({k: new["metrics"][j][k] for k in m} == m for j, m in old["metrics"].items())
    assert rq3["trials"]["ambit-worker-profiles-noaa-rm213/agent"]["metrics"]["logical_copy_bytes"]["subtotal"] == copies
    return dict(noaa=dict(switched=switched, retained=retained, switched_receive_delta=switched_delta,
                          retained_receive_delta=retained_delta, receive_delta=switched_delta + retained_delta),
                rm213=dict(jobs=0, copy_bytes=copies, dns_queries=queries),
                sh202=dict(visits=len(shared), accepted=sorted(accepted), linked_job="14989", outstanding=0),
                e269=dict(job="15143", member_results=sorted(member_outputs)),
                e332_archive_jobs=sorted(str(b["job"]) for b in positive),
                historical_coordinates_unchanged=sum(len(r["metrics"]) for r in original["comparisons"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    print(json.dumps(audit(parser.parse_args().output), sort_keys=True))
