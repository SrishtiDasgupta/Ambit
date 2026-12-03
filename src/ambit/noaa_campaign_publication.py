"""Publish a detached NOAA table for one audited campaign assignment."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from .attributed_operations import encode, export, publication
from .hermes_science_replay import _ordinary
from .noaa_fixed_b_qualification import HOSTS
from .noaa_fixed_b_result import host_audit
from .noaa_oisst_worker_profile_replay import _proxy_operations


def read(path):
    return json.loads(path.read_bytes())


def pin(path):
    return sha256(path.read_bytes()).hexdigest()


def phase_windows(worker: dict, access: dict) -> dict[str, tuple[dict, dict]]:
    return {
        "policy_probe": (access["begin"], access["end"]),
        "science_network": (worker["process_begin"], worker["process_end"]),
    }


def out_of_phase_raw_transfer(sensor: dict, capture: tuple[int, int], phases: list[tuple[int, int]]) -> bool:
    """Check whether every counted transfer exception was Linux IPv6 ICMP raw I/O before the rank phases."""
    losses = sensor["health"]["pending_update_failures"]
    detail = sensor["loss_detail"]
    examples = sensor["unsupported"]
    return (
        bool(phases) and losses > 0
        and detail.get("detail_capture_failures") == detail.get("detail_unsupported_socket_type") == losses
        and all(not value for key, value in detail.items()
                if key not in ("detail_capture_failures", "detail_unsupported_socket_type"))
        and all(key in detail for key in ("entry_capture_failures", "join_misses", "peer_resolution_misses"))
        and sensor["unsupported_summary"] == {"total": losses, "reported": losses, "unreported": 0}
        and len({(row.get("tid"), row["entry_boot_ns"]) for row in examples}) == len(examples) == losses
        and all((item["family"], item["type"], item["protocol"]) == (10, 3, 58)
                and capture[0] <= item["entry_boot_ns"] < min(begin for begin, _ in phases) <= capture[1]
                for item in examples)
    )


def raw_network(root: Path, bundle: dict, case: dict, members: dict[str, bytes]) -> dict:
    """Recount connections from the native archives with ordinary phase witnesses."""
    jobs = {job["job_id"]: job for job in case["jobs"]}
    hosts = {}
    ranks = []
    for host in HOSTS:
        final = read(root / f"final-state-{host}.json")
        restore = (final["selected_release"] == bundle["observer_target"]["hosts"][host]["previous_release"]
                   and not final["owner_exists"] and not final["socket_exists"])
        native = case["login"] if host == HOSTS[0] else case["hosts"].get(host)
        hosts[host] = {"restored": restore, "native": None}
        if native is None:
            continue
        release = read(root.parent / f'{bundle["stage"]}-{host}.json')
        windows = []
        anchors = []
        matches = []
        if host == HOSTS[0]:
            windows.extend(json.loads(members[name]) for name in ("journal/trial-begin.json", "journal/trial-end.json")
                           if name in members)
        for step in native.get("cases", []):
            job = jobs[step["job_id"]]
            witnesses = {w["rank"]: w for w in job["workers"] if w["host"] == host}
            access = {w["rank"]: w for w in job["access_checks"] if w["host"] == host}
            for rank in step["workers"]:
                index = rank["rank"]
                if rank.get("unresolved") or "exec_sequence" not in rank:
                    continue
                worker, view = witnesses[index], access[index]
                phases = phase_windows(worker, view)
                windows.extend(witness for pair in phases.values() for witness in pair)
                anchors.append(dict(rank=index, pid=rank["pid"], cgroup_id=rank["cgroup_id"],
                                    begin_ns=view["begin"]["observed_boottime_ns"],
                                    end_ns=worker["process_end"]["observed_boottime_ns"]))
                matches.append((step["job_id"], rank, worker, view, phases))
        audit, connections = host_audit(root, host, release, anchors, native, windows)
        hosts[host]["native"] = audit
        transfer = audit["sensors"]["network-transfer"]
        checks = audit["checks"]
        phase_times = [(b["observed_boottime_ns"], e["observed_boottime_ns"])
                       for _, _, _, _, phases in matches for b, e in phases.values()]
        other_counters_ok = all(transfer["health"].get(key) == 0 for key in (
            "abi_records_rejected", "pending_misses", "ring_reservation_failures", "runtime_status", "userspace_write_failures",
        ))
        hosts[host]["only_out_of_phase_raw_transfer"] = (
            audit["archived"] and native["health"]["network-transfer"]["collector_exit_code"] == 1
            and transfer["source_and_counts_verified"] and other_counters_ok
            and all(checks[key] for key in ("release", "identity", "interval", "scope", "attribution_sources", "network-connect"))
            and out_of_phase_raw_transfer(transfer, audit["capture_interval_ns"], phase_times)
        )
        for job, rank, worker, view, phases in matches:
            sockets = {
                phase: _proxy_operations(rank["pid"], rank["cgroup_id"], view["netns_inode"],
                                         begin["observed_boottime_ns"], end["observed_boottime_ns"],
                                         connections, ())
                for phase, (begin, end) in phases.items()
            }
            ranks.append(dict(host=host, job=job, step=worker["step_id"], rank=rank["rank"],
                              pid=rank["pid"], exec_sequence=rank["exec_sequence"],
                              process=worker["process_begin"], cgroup_id=rank["cgroup_id"],
                              sources=worker["input_sources"], scientific_opens=rank.get("scientific_opens", []),
                              proxy_status=view["probe"].get("proxy_connect_status"), sockets=sockets,
                              agrees=all([s["connection_record"] for s in values] ==
                                         [s["connection_record"] for s in rank.get(phase, [])]
                                         for phase, values in sockets.items())))
    return dict(hosts=hosts, ranks=sorted(ranks, key=lambda r: (r["job"], r["rank"])))


def detached_analysis(source_root: Path, target: Path, spec: Path) -> None:
    with TemporaryDirectory() as directory:
        detached=Path(directory)
        pkg=detached/"src/ambit"
        pkg.mkdir(parents=True)
        for name in ("attributed_operations.py","attributed_analysis.py"):
            shutil.copyfile(Path(__file__).with_name(name),pkg/name)
        shutil.copytree(target/"table",detached/"table")
        shutil.copyfile(spec,detached/"spec.json")
        program="""import os,pathlib,runpy,sys
root=pathlib.Path(sys.argv[1])
def guard(event,args):
    if event in ('open','os.listdir','os.scandir') and isinstance(args[0],(str,bytes)) and pathlib.Path(os.fsdecode(args[0])).resolve().is_relative_to(root):
        raise PermissionError('sealed campaign sources withheld')
sys.addaudithook(guard)
sys.path.insert(0,os.getcwd())
sys.argv=['operations','analyze','--bundle','table','--spec','spec.json','--output','analysis']
runpy.run_module('src.ambit.attributed_operations',run_name='__main__')"""
        subprocess.run([sys.executable,"-I","-B","-c",program,str(source_root.resolve())],cwd=detached,check=True)
        shutil.copytree(detached/"analysis",target/"analysis")


def publish(root: Path, output: Path) -> dict:
    replay = read(root/"campaign-result-v1.json")
    if replay["schema"] != "ambit.noaa-campaign-result/v1" or replay["bundle_sha256"] != pin(root/"bundle.json"):
        raise ValueError("campaign result and bundle differ")
    ordinary, members = _ordinary(root,"agent",allow_incomplete=True)
    case = replay["cases"]["agent"]
    native = raw_network(root, read(root/"bundle.json"), case, members)
    group = dict(adapter="noaa-hermes/v1", group="comparison", bundle=root.name+"/bundle.json",
                 replay=root.name+"/campaign-result-v1.json", archives={"agent":root.name+"/agent-records.tar.gz"})
    sources = [group["bundle"],group["replay"],*group["archives"].values()]
    spec = Path(__file__).resolve().parents[2]/"docs/ambit/attributed_measurements_v1.json"
    with publication(output) as target:
        selection = dict(schema="ambit.operation-selection/v1",groups=[group],
                         sources={name:pin(root.parent/name) for name in sources})
        (target/"selection.json").write_bytes(encode(selection))
        export(target/"selection.json",root.parent,target/"table","full",spec)
        detached_analysis(root.parent, target, spec)
        counts=read(target/"analysis/analysis.json")["trials"][root.name+"/agent"]
        accepted=sorted({json.loads(raw)["job_id"] for name,raw in members.items()
                         if name.endswith("/slurm/accepted.json")})
        operations={row["id"]:row for row in map(json.loads,(target/"table/operations.jsonl").read_text().splitlines())}
        jobs_agree=counts["jobs"]["union"]==accepted
        network={}
        for field,key in (("policy_probe","probe_sockets"),("science_network","science_sockets")):
            observed=sorted((host,socket["connection_record"]) for host,context in case["hosts"].items()
                            for step in context["cases"] for rank in step["workers"] for socket in rank.get(field,[]))
            rows=[operations[identifier] for identifier in counts[key]["row_ids"]]
            published=sorted((r["process"]["host"],r["order"]) for r in rows)
            raw = sorted((r["host"], s["connection_record"]) for r in native["ranks"] for s in r["sockets"][field])
            network[field]=dict(agreement=raw==observed==published,addresses=raw,total=counts[key]["total"],
                                subtotal=counts[key]["subtotal"],coverage=counts[key]["coverage"])
        eligible_hosts = {host for host, value in native["hosts"].items() if value["native"] and value["restored"]
                          and (value["native"]["complete"] or value["only_out_of_phase_raw_transfer"])}
        expected = {f'{j["job_id"]}/{rank}' for j in case["jobs"] for rank in range(j["rank_count"])}
        recovered = [f'{r["job"]}/{r["rank"]}' for r in native["ranks"] if r["host"] in eligible_hosts and r["agrees"]]
        corroborated = bool(expected) and set(recovered) == expected and len(recovered) == len(expected) and jobs_agree
        scoped = {phase: len(row["addresses"]) if corroborated and row["agreement"] else None
                  for phase, row in network.items()}
        result=dict(run=root.name,scientific_outcome=replay["scientific_outcome"],
                    jobs_agree=jobs_agree,accepted_jobs=accepted,network=network,
                    phase_scoped_proxy_connections=scoped,
                    all_recounts_agree=jobs_agree and all(n["agreement"] for n in network.values()),
                    ordinary_complete=not ordinary.get("incomplete"),
                    analysis_sha256=pin(target/"analysis/analysis.json"))
        (target/"audit.json").write_bytes(encode(result))
        (target/"native-audit.json").write_bytes(encode(native))
    return result


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run",type=Path)
    parser.add_argument("--output",required=True,type=Path)
    args=parser.parse_args()
    print(json.dumps(publish(args.run,args.output)))
