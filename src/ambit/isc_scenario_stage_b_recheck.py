"""Independent native-record recount for the S1 and S2 fixed controls."""
from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path
import json

from .study_history_noaa import file_records, worker_socket_records
from .worker_profile_replay import _verified_members

STATION = "USW00014739.dly"


def document(path: Path) -> dict:
    return json.loads(path.read_bytes())


def captures(root: Path, host: str) -> tuple:
    path=root/"sealed-inputs"/f"{host}.json"
    receipt=document(path)
    archive=path.with_suffix(".tar.gz")
    data,pins=_verified_members(archive,receipt,root.name.removeprefix("ambit-"))
    return archive,data,pins,receipt


def opened(files: list, pid: int, start: int, end: int, path: str) -> list:
    return [(number,op) for number,op in files if op.tgid==pid
            and start<=op.entry_boot_ns<=op.exit_boot_ns<=end
            and path.encode() in (op.input_path,op.resolved_path)]


def recount_s1(root: Path, cases: list[dict]) -> list[dict]:
    rows=[]
    cache={}
    for trial in cases:
        folder=root/"ordinary"/trial["case"]
        for rank in range(8):
            begin=document(folder/"work"/f"science-begin-{rank}.json")
            end=document(folder/"work"/f"science-end-{rank}.json")
            start,stop=begin["process_begin"],end["process_end"]
            assert (start["pid"],start["boot_id"],start["host"])==(stop["pid"],stop["boot_id"],stop["host"])
            host,pid=start["host"],start["pid"]
            if host not in cache:
                archive,data,pins,receipt=captures(root,host)
                cache[host]=archive,data,pins,receipt,file_records(data)
            archive,data,pins,receipt,files=cache[host]
            binding=receipt["audit"]["binding"]
            assert binding["boot_id"]==start["boot_id"] and binding["source_host"]==host
            lo,hi=start["observed_boottime_ns"],stop["observed_boottime_ns"]
            day,=begin["input_sources"]
            path=f"/job-inputs/oisst-avhrr-v02r01.{date.fromisoformat(day):%Y%m%d}.nc"
            hits=opened(files,pid,lo,hi,path)
            relevant=[]
            for number,record in worker_socket_records(data,"network-connect",pid):
                peer=record.remote_endpoint
                if (lo<=record.entry_boot_ns<=record.exit_boot_ns<=hi and record.operation.value=="connect"
                    and record.result_errno in (0,115) and peer and peer.transport.value=="tcp"
                    and peer.address==b"127.0.0.1" and peer.port==18380):
                    relevant.append(dict(ordinal=number,cgroup_id=record.cgroup_id,cookie=record.socket_cookie,
                                         network_namespace_inode=record.network_namespace_inode,
                                         errno=record.result_errno))
            capture_health=receipt["replay"]["native_source_audit"]["sources"]
            rows.append(dict(run_id=trial["run_id"],job=trial["job_id"],rank=rank,host=host,day=day,
                path=path,failed_open_count=sum(op.result_errno==2 for _,op in hits),
                successful_open_count=sum(op.result>=0 for _,op in hits),proxy_connect_count=len(relevant),
                failed_open_ordinals=[number for number,op in hits if op.result_errno==2],
                open_source_sha256=pins["filesystem/filesystem.raw"],socket_source_sha256=pins["network-connect/events.raw"],
                raw_capture=str(archive),archive_proxy_events=relevant,
                file_coverage=capture_health["filesystem"]["status"],connect_coverage=capture_health["network-connect"]["status"]))
    return rows


def recount_s2(root: Path, cases: list[dict]) -> list[dict]:
    rows=[]
    cache={}
    for trial in cases:
        folder=root/"ordinary"/trial["case"]
        for place in trial["placement"]:
            host,rank=place["host"],place["rank"]
            local=document(folder/f"staged-{host}.json")
            member=document(folder/"work"/f"member-{rank}.json")
            if host not in cache:
                archive,data,pins,receipt=captures(root,host)
                cache[host]=archive,pins,receipt,file_records(data)
            archive,pins,receipt,files=cache[host]
            coverage=receipt["replay"]["native_source_audit"]["sources"]["filesystem"]["status"]
            boot=receipt["audit"]["binding"]["boot_id"]
            stage_begin,stage_end=local["staging_before"],local["staging_after"]
            app_begin,app_end=member["before"],member["after"]
            assert boot==stage_begin["boot_id"]==stage_end["boot_id"]==app_begin["boot_id"]==app_end["boot_id"]
            stage_hits=opened(files,stage_begin["pid"],stage_begin["time_ns"],stage_end["time_ns"],local["path"])
            creates=[(ordinal,op) for ordinal,op in stage_hits if op.flags&64 and op.result>=0]
            seed=local.get("seed")
            seeded=[]
            if seed:
                seeded=opened(files,seed["before"]["pid"],seed["before"]["time_ns"],seed["after"]["time_ns"],local["path"])
                seeded=[(ordinal,op) for ordinal,op in seeded if op.flags&64 and op.result>=0]
            (read_no,read),=[v for v in opened(files,app_begin["pid"],app_begin["time_ns"],app_end["time_ns"],
                                              f"/node-inputs/{STATION}") if v[1].result>=0]
            matches=[n for n,op in creates+seeded if (op.inode,op.device_major,op.device_minor)==
                     (read.inode,read.device_major,read.device_minor)]
            rows.append(dict(run_id=trial["run_id"],job=place["job_id"],rank=rank,host=host,
                             raw_capture=str(archive),source_sha256=pins["filesystem/filesystem.raw"],
                             filesystem_coverage=coverage,read_record=read_no,
                             read_object=dict(boot_id=boot,device=[read.device_major,read.device_minor],inode=read.inode,
                                              mount_id=read.mount_id,mount_namespace_inode=read.mount_namespace_inode),
                             stage_creates=[n for n,_ in creates],stale_seed_creates=[n for n,_ in seeded],
                             preparation_record_matches=matches,zero_cache_creates=(not creates) if coverage=="clean" else None,
                             pre_run_digest=local["sha256"]))
    return rows


def recount(answers_path: Path) -> dict:
    roots=[Path("temp")/f"ambit-worker-profiles-isc-{suffix}" for suffix in ("s1","s2")]
    cohorts=[[r for r in document(root/"ordinary/controller-result.json")["cases"] if r["case"]!="qualification"]
             for root in roots]
    s1=recount_s1(roots[0],cohorts[0])
    s2=recount_s2(roots[1],cohorts[1])
    answers=document(answers_path)["rows"]
    q5={(row["run_id"],unit["rank"]):unit["observed"] for row in answers if row["view"]=="AMBIT"
        and row["scenario"]=="s1" and row["question"]=="Q5" for unit in row["scoped_named_operations"]}
    q1={(row["run_id"],unit["rank"]):unit for row in answers if row["view"]=="AMBIT"
        and row["scenario"]=="s2" and row["question"]=="Q1" for unit in row["units"]}
    for item in s1:
        primary=q5[item["run_id"],item["rank"]]
        item["agrees_with_reader"]=all(primary[key]==item[field] for key,field in (
            ("successful_staged_open","successful_open_count"),("failed_staged_open","failed_open_count"),
            ("proxy_connect","proxy_connect_count")))
    for item in s2:
        primary=q1[item["run_id"],item["rank"]]
        row=item["read_object"]
        item["agrees_with_reader"]=(primary["cache_stage_replacement_creates"]==len(item["stage_creates"])
            and any(all(match[k]==v for k,v in row.items()) for match in primary["backing_object"]))
    return dict(schema="ambit.isc27-stage-b-independent-recheck/v1",s1=s1,s2=s2,
                disagreements=[dict(run_id=r["run_id"],rank=r["rank"]) for r in s1+s2 if not r["agrees_with_reader"]])


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("answers",type=Path)
    args=cli.parse_args()
    print(json.dumps(recount(args.answers),indent=2,sort_keys=True))
