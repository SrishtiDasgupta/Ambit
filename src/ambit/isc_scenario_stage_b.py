"""Replay v3 Stage B on sealed NOAA and GR4J controls using the pilot masks."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import date
import gzip
from hashlib import sha256
import json
from pathlib import Path
from typing import Any

from .isc_view_first_test import VIEWS, capture_refs, mask, translate_path, worker_records
from .network_dns_dynamic_capture import decode_dynamic_dns_records, parse_query
from .study_history_noaa import file_records, life_sources
from .worker_profile_replay import _native_notices, _rank_process_intervals, _verified_members

Record = dict[str, Any]
SCHEMA = "ambit.isc27-stage-b/v1"
HOSTS = ("white-lion-login", *(f"white-lion-node{i}" for i in range(4,8)))
CATEGORIES = ("successful file open","failed file open","network connect","network transfer","DNS")
STATION = "USW00014739.dly"


def score(expected: object, observed: object, label: str) -> str:
    if label == "not_applicable":
        return "not_applicable"
    if expected is None or label == "unknown":
        return "unknown"
    return "correct" if expected == observed else "wrong"


def s1_preparation_units(trial: Record) -> list[str]:
    if trial.get("scientific_verdict",{}).get("scientific_result")!="pass":
        return []
    return sorted(item["date"] for item in trial["preparation"]["inputs"])


def s2_declared_origin() -> tuple[Record,Record]:
    return {"label":"declared","value":"current"},{"label":"unknown","value":None}


def evidence_id(row: Record) -> tuple[str,str,int]:
    ref=row["evidence"]
    return ref["file"],ref["member"],ref["record"]


def inventory(projected: list[Record], full: list[Record]) -> Record:
    categories={}
    for row in full:
        if row["kind"]=="worker_open":
            category="successful file open" if row["outcome"]=="success" else "failed file open"
        elif row["kind"]=="worker_dns":
            category="DNS"
        elif row["kind"]=="worker_socket":
            channel=row["channel"]
            if channel=="network-connect" and row["operation"]!="connect":
                continue
            if channel=="network-transfer" and row["operation"] not in {"send","receive"}:
                continue
            category="network connect" if channel=="network-connect" else "network transfer"
        else:
            continue
        categories[evidence_id(row)]=category
    witnessed={evidence_id(r) for r in projected if r["kind"] in {"worker_open","worker_socket","worker_dns"}}
    common=witnessed.intersection(categories)
    counts=Counter(categories[key] for key in common)
    totals=Counter(categories.values())
    return dict(counts={name:counts[name] for name in CATEGORIES},total=len(common),
                ambit_witnessed_counts={name:totals[name] for name in CATEGORIES},
                share_of_ambit_witnessed=dict(numerator=len(common),denominator=len(categories)),
                exact_inventory_score="unknown")


def digest(raw: bytes) -> str:
    return sha256(raw).hexdigest()


def read(path: Path, inputs: dict[str,str]) -> Record:
    raw=path.read_bytes()
    inputs[str(path)]=digest(raw)
    return json.loads(raw)


def locator(path: Path, pointer: str="") -> Record:
    return dict(file=str(path),pointer=pointer)


def unit(key: str, expected: object, observed: object, label: str,
         evidence: list[Record], oracle: list[Record], **detail: Any) -> Record:
    return dict(unit=key,expected=expected,value=observed,label=label,
                score=score(expected,observed,label),evidence=evidence,truth_evidence=oracle,**detail)


def job_id(row: Record, scenario: str) -> str | None:
    return row.get("job_id") if scenario=="s1" else row.get("members_job",{}).get("job_id")


def rank_witnesses(folder: Path, scenario: str, inputs: dict[str,str]) -> list[tuple[Path,Record]]:
    files=sorted((folder/"work").glob("science-begin-*.json" if scenario=="s1" else "member-*.json"))
    return [(path,read(path,inputs)) for path in files]


def source_path(day: str) -> str:
    return "/job-inputs/oisst-avhrr-v02r01."+date.fromisoformat(day).strftime("%Y%m%d")+".nc"


def native_rows(root: Path, cases: list[Record], scenario: str, inputs: dict[str,str], *,
                scoped_captures=None, ordinary_root: Path | None = None
                ) -> tuple[list[Record],dict,dict]:
    jobs={}
    observed=defaultdict(list)
    for case in cases:
        folder=(root/"ordinary" if ordinary_root is None else ordinary_root)/case["case"]
        current_job=job_id(case,scenario)
        if current_job is None:
            continue
        launch_path=folder/("launch.json" if scenario=="s1" else "members-launch.json")
        launch=read(launch_path,inputs)
        jobs[current_job]=launch
        for path,row in rank_witnesses(folder,scenario,inputs):
            observed[row["host"]].append((current_job,launch,path,row))
        if scenario=="s2":
            jobs[case["staging"]["job_id"]]=read(folder/"cache-launch.json",inputs)
    records, health, raw_files = [], {}, {}
    if scoped_captures is None:
        def sources():
            for host in HOSTS:
                cap=root/"sealed-inputs"/f"{host}.json"
                receipt=read(cap,inputs)
                archive=cap.with_suffix(".tar.gz")
                data,pins=_verified_members(archive,receipt,root.name.removeprefix("ambit-"))
                inputs[str(archive)]=receipt["archive"]["sha256"]
                restored=read(root/f"observer-restored-{host}.json",inputs)
                plan=read(root/"plan.json",inputs)
                previous=plan["observer_release"]["hosts"][host]
                assert restored["final"]["release"]==previous["previous_release"]
                yield host, None, data, pins, receipt["replay"]["native_source_audit"]["sources"], None
        captured = sources()
    else:
        captured = ((scope.host, scope.job, scope.members, scope.pins, scope.health, scope.evidence)
                    for scope in scoped_captures)
    for host, scope_job, data, pins, source_health, evidence in captured:
        host_health = health.setdefault(host, {})
        for name, row in source_health.items():
            if host_health.get(name, "clean") == "clean":
                host_health[name] = row["status"]
        binding,_,life,execs=life_sources(data)
        boot=binding["boot_id"]
        raw_files[host]=(dict(file_records(data)),pins["filesystem/filesystem.raw"],boot)
        if host=="white-lion-login":
            continue
        notices=[n for n in _native_notices(data["notices.jsonl"],host,boot) if str(n["job_id"]) in jobs]
        intervals,_=_rank_process_intervals(life,execs,notices)
        images={}
        for job,launch,path,row in observed[host]:
            if scope_job is not None and job != scope_job:
                continue
            marker=row["process_begin"] if scenario=="s1" else row["before"]
            moment=marker.get("observed_boottime_ns",marker.get("time_ns"))
            assert marker["boot_id"]==boot and row["job_id"]==job and row["step_id"]=="0"
            pid=marker["pid"]
            matches=[(lo,hi) for lo,hi,task in intervals[pid] if task==(int(job),0,row["rank"]) and lo<=moment<=hi]
            if len(matches)!=1:
                continue
            lo,hi=matches[0]
            args=launch["worker"]
            args=tuple(v.encode() for v in args[args.index("/usr/bin/python3"):])
            images_seen=[exe for exe in execs if exe.tgid==pid and lo<=exe.boot_ns<=moment and exe.observed_argv==args]
            if len(images_seen)==1:
                exe=images_seen[0]
                images[job,row["rank"]]=dict(host=host,pid=pid,cgroup=exe.cgroup_id,begin=exe.boot_ns,end=hi,
                                           exec_record=exe.sequence,argv=[a.decode() for a in args])
        host_rows=worker_records(root.parent,root.name,host,data,jobs,images,evidence=evidence)
        for row in host_rows:
            ref=row["evidence"]
            if evidence is None:
                name=ref["member"].split("/",1)[1]
                ref["source_sha256"]=pins[name.removeprefix("notices/")]
            if row["kind"]=="worker_open":
                raw=raw_files[host][0][ref["record"]]
                row.update(flags=raw.flags,entry_ns=raw.entry_boot_ns,exit_ns=raw.exit_boot_ns,
                           native_outcome=raw.result,boot_id=boot,cgroup_id=raw.cgroup_id)
            records.append(row)
        for ordinal,entry in enumerate(decode_dynamic_dns_records(data["network-dns/events.raw"]),1):
            owners={task for lo,hi,task in intervals.get(entry.tgid,[]) if lo<=entry.query_boot_ns<hi}
            if len(owners)==1:
                job,step,rank=owners.pop()
                ref = (capture_refs(root.parent, root.name, host, "network-dns/events.raw", record=ordinal)
                       if evidence is None else evidence("network-dns/events.raw", record=ordinal))
                ref["source_sha256"]=pins["network-dns/events.raw"]
                records.append(dict(kind="worker_dns",job=str(job),step=str(step),rank=rank,host=host,
                                    operation={1:"response",2:"failed send",3:"wire query"}[entry.record_type],
                                    name=parse_query(entry.query_payload).query_name.decode("ascii","backslashreplace"),
                                    server_port=entry.server_port,evidence=ref))
    return records,health,raw_files


def s1_units(view: str, trial: Record, folder: Path, full: list[Record], projected: list[Record],
             raw_files: dict, health: dict, inputs: dict[str,str], *, login_evidence=None
             ) -> tuple[list[Record],list[Record],list[Record]]:
    truth={day["date"]:day for day in trial["scientific_verdict"]["days"]}
    prep={v["date"]:v for v in trial["preparation"]["inputs"]}
    proof=locator(folder/"result.json","/preparation/inputs")
    assertion=locator(folder/"result.json","/declared")
    checker=locator(folder/"result.json","/scientific_verdict")
    launch=read(folder/"launch.json",inputs)
    begins={r["rank"]:r for _,r in rank_witnesses(folder,"s1",inputs)}
    views=[]
    prep_units=[]
    named=[]
    for day, expected in sorted(truth.items()):
        rank,host=expected["rank"],expected["host"]
        view_open=[r for r in projected if r["kind"]=="worker_open" and r["rank"]==rank and r["path"]==source_path(day)]
        success=[r for r in view_open if r.get("outcome","success")=="success"]
        absent=[r for r in view_open if r.get("errno")==2]
        proxy=[r for r in projected if r["kind"]=="worker_socket" and r["rank"]==rank and
               r["image_role"]=="application" and r["channel"]=="network-connect" and r["operation"]=="connect"
               and r["outcome"] in {0,115} and r["endpoint"] and
               (r["endpoint"]["address"],r["endpoint"]["port"])==("127.0.0.1",18380)]
        wanted="staged" if day in prep else "archive"
        value=None
        label="unknown"
        refs=[]
        if success:
            refs=[r["evidence"] for r in success]
            translated = translate_path(source_path(day),launch["binds"])
            if view=="AMBIT" or (view=="V4" and day in prep and translated and
                                  Path(translated).parent==Path(trial["preparation"]["staged_path"])):
                value,label="staged","resolved"
                if view=="V4":
                    refs.append(proof)
        elif absent and proxy:
            value,label="archive","resolved"
            refs=[r["evidence"] for r in absent+proxy]
        elif view in {"V1","V4"}:
            value,label="staged","declared"
            refs=[assertion]
        opened=[]
        if view=="AMBIT" and value=="staged":
            path=translate_path(source_path(day),launch["binds"])
            begin,end=(trial["preparation"][k]["observed_boottime_ns"] for k in ("begin","end"))
            fs,pin,_=raw_files["white-lion-login"]
            for number,event in fs.items():
                if (event.result>=0 and event.flags & 64 and begin<=event.entry_boot_ns<=event.exit_boot_ns<=end
                        and any(r["inode"]==event.inode for r in success)
                        and isinstance(path,str) and path.encode() in (event.input_path,event.resolved_path)):
                    ref = (capture_refs(folder.parents[2], folder.parents[1].name, "white-lion-login",
                                        "filesystem/filesystem.raw", record=number) if login_evidence is None
                           else login_evidence("filesystem/filesystem.raw", record=number))
                    opened.append(dict(ref,source_sha256=pin))
            if opened:
                refs+=opened
            else:
                label,value="unknown",None
        objects=[{k:r[k] for k in ("host","boot_id","device","inode","mount_id","mount_namespace_inode")}
                 for r in success] if view=="AMBIT" else []
        views.append(unit(f"{trial['job_id']}/0/{rank}/{day}",wanted,value,label,refs or [checker],
                          [proof,checker],host=host,rank=rank,day=day,
                          object_identity=objects,preparation_witness=opened or None,
                          strict=score(wanted,None,"unknown") if label=="declared" else score(wanted,value,label)))
        if day in s1_preparation_units(trial):
            inferred=(value=="staged") if value is not None else None
            prep_units.append(unit(f"{trial['job_id']}/prepare/{day}",True,inferred,label,refs or [checker],
                                   [proof,checker],host=host,rank=rank,day=day))
        observed={"successful_staged_open":len(success),"failed_staged_open":len(absent),
                  "proxy_connect":len(proxy)}
        if view=="AMBIT" and rank not in begins:
            observed["coverage"]="missing science phase"
        named.append(dict(rank=rank,host=host,day=day,observed=observed,
                          evidence=[r["evidence"] for r in view_open+proxy],
                          forest_status=health[host]["process"]))
    return views,prep_units,named


def s2_units(view: str, trial: Record, folder: Path, projected: list[Record], health: dict) -> list[Record]:
    result=[]
    for place in sorted(trial["placement"],key=lambda row:row["rank"]):
        host,rank=place["host"],place["rank"]
        node=trial["node_truth"][host]
        wanted="stale" if host==trial["stale_node"] else "current"
        oracle=[locator(folder/f"staged-{host}.json"),locator(folder/"result.json","/placement")]
        opened=[r for r in projected if r["kind"]=="worker_open" and r["job"]==place["job_id"] and
                r["rank"]==rank and r["path"]==f"/node-inputs/{STATION}" and r.get("outcome","success")=="success"]
        created=[r for r in projected if r["kind"]=="worker_open" and r["job"]==node["job_id"] and r["host"]==host
                 and r["path"]==node["path"] and r.get("flags",0)&64 and r.get("outcome")=="success"
                 and node["staging_before"]["time_ns"]<=r["entry_ns"]<=r["exit_ns"]<=node["staging_after"]["time_ns"]]
        seed=node.get("seed")
        seeded=[r for r in projected if seed and r["kind"]=="worker_open" and r["job"]==node["job_id"]
                and r["host"]==host and r["path"]==node["path"] and r.get("flags",0)&64 and r.get("outcome")=="success"
                and seed["before"]["time_ns"]<=r["entry_ns"]<=r["exit_ns"]<=seed["after"]["time_ns"]]
        object_matches=lambda action: any((op["boot_id"],op["device"],op["inode"]) ==
                                         (action["boot_id"],action["device"],action["inode"]) for op in opened)
        current=any(object_matches(action) for action in created)
        stale=not created and any(object_matches(action) for action in seeded)
        match_attempt=view=="AMBIT" and health[host]["filesystem"]=="clean" and (current or stale)
        if match_attempt:
            answer=dict(label="resolved",value="current" if current else "stale")
            strict=answer
        elif view in {"V1","V4"}:
            answer,strict=s2_declared_origin()
        else:
            answer=strict=dict(label="unknown",value=None)
        support=[r["evidence"] for r in opened+created+seeded]
        support.append(locator(folder/"members-launch.json","/worker"))
        result.append(unit(f"{place['job_id']}/0/{rank}/{place['member']}",wanted,answer["value"],answer["label"],support,oracle,
            host=host,rank=rank,forcing_digest_truth=node["sha256"],
            backing_object=[{k:r[k] for k in ("host","boot_id","device","inode","mount_id","mount_namespace_inode")}
                            for r in opened] if view=="AMBIT" else [],
            cache_stage_replacement_creates=len(created) if match_attempt else None,
            alternative_path_identity=dict(**strict,score=score(wanted,strict["value"],strict["label"]))))
    return result


def run_rows(scenario: str, root: Path, health: dict, cases: list[Record]) -> list[Record]:
    result=[]
    for case in cases:
        base=root/"ordinary"/case["case"]
        if scenario=="s1":
            jobs=[case.get("job_id")]
            verdict=case.get("scientific_verdict",{"scientific_result":"fail","reason":case.get("error")})
            nodes=verdict.get("hosts",[])
        else:
            jobs=[case["staging"]["job_id"],case.get("members_job",{}).get("job_id")]
            verdict=case.get("science",{"passed":False,"reason":case.get("error")})
            nodes=sorted(case.get("node_truth",{}))
        plan=json.loads((root/"plan.json").read_bytes())["observer_release"]
        result.append(dict(run_id=case["run_id"],scenario=scenario,job_ids=jobs,nodes=nodes,
                           qualification=case["case"]=="qualification",scientific_verdict=verdict,
                           observer_release={host:fields["release"] for host,fields in plan["hosts"].items()},
                           coverage_health=health,evidence=locator(base/"result.json"),
                           **({"stale_node":case["stale_node"]} if scenario=="s2" else {})))
    return result


def summarize(answers: list[Record], runs: list[Record]) -> tuple[str,Record]:
    counts={}
    lines=["# ISC Stage B fixed scenarios","",
           "Scores use the fixed run plan, controller evidence and independent scientific checker. "
           "Counts cover scored question units. The Q5 inventory is descriptive and its totals are witnessed operations.",""]
    for scenario,title in (("s1","S1 NOAA silent fallback"),("s2","S2 GR4J node-local cache")):
        subset=[r for r in answers if r["scenario"]==scenario]
        counts[scenario]={}
        lines.extend([f"## {title}","","| Question | V1 | V2 | V3 | V4 | AMBIT | Independent truth |",
                      "| --- | --- | --- | --- | --- | --- | --- |"])
        def counts_for(rows: list[Record], view: str) -> dict:
            observed=Counter(u["score"] for r in rows if r["view"]==view for u in r["units"])
            return {key:observed[key] for key in ("correct","wrong","unknown","not_applicable")}
        def display(c: dict) -> str:
            return f"{c['correct']} correct / {c['wrong']} wrong / {c['unknown']} unknown"
        truth={
            "Q1":"Fixed preparation and independent checker" if scenario=="s1" else "Per-node pre-run digest and placed member",
            "Q2":"Six actual preparation actions per passing job",
            "Q5":"Named scientific operations only. Exhaustive truth unavailable.",
        }
        for question in sorted({r["question"] for r in subset}):
            rows=[r for r in subset if r["question"]==question]
            lines.append("| "+" | ".join([question,*[display(counts_for(rows,v)) for v in VIEWS],truth[question]])+" |")
        for view in VIEWS:
            counts[scenario][view]=counts_for(subset,view)
        lines.extend(["","### V4 sufficiency and missed expectations",""])
        for question in sorted({r["question"] for r in subset}):
            good=[u for r in subset if r["view"]=="V4" and r["question"]==question for u in r["units"] if u["score"]=="correct"]
            if good:
                lines.append(f"- {question} was sufficient at {len(good)} units. "+", ".join(u["unit"] for u in good)+".")
        if scenario=="s1":
            lines.extend([
                "- For Q1 the declared staged source disagrees with the fixed oracle on the two intentionally unstaged dates per run.",
                "- The predicted Q2 error did not occur. Each of the six actual preparation actions supplied data used by the passing job. "
                "The two unstaged dates have no eligible preparation unit.",
                "- For Q5 the exact inventory score is unknown in every view. The AMBIT observations retain the staged-file ENOENT and "
                "the corresponding proxy connect on the reading rank. The witnessed counts and overlap are reported per run in the answers.",
                "- One worker host has an incomplete transfer source. This does not invalidate the ranked filesystem or connect witnesses.",
            ])
            lines.extend(["","### Q5 witnessed inventory across five jobs","",
                          "| View | Successful opens | Failed opens | Connects | Transfers | DNS | Share of AMBIT witnesses |",
                          "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"])
            for view in VIEWS:
                entries=[r["witnessed_inventory"] for r in subset if r["view"]==view and r["question"]=="Q5"]
                totals=[str(sum(c["counts"][key] for c in entries)) for key in CATEGORIES]
                matched=sum(c["share_of_ambit_witnessed"]["numerator"] for c in entries)
                witnessed=sum(c["share_of_ambit_witnessed"]["denominator"] for c in entries)
                lines.append("| "+" | ".join([view,*totals,f"{matched} / {witnessed}"])+" |")
        else:
            passed=sum(r["scientific_verdict"].get("passed",False) for r in runs if r["scenario"]==scenario)
            lines.extend([
                "- V4's declared current-file origin disagrees with the older pre-run digest on the one stale node in each run. "
                "The strict pathname reading leaves the version unknown.",
                "- AMBIT links each ranked read to a node-local backing object and distinguishes cache-install events from the stale hit. "
                "The stale node's earlier seed create is witnessed. No replacement create occurs in its subsequent cache staging window.",
                f"- The predicted scientific failure did not occur. The independent GR4J checker passed {passed} of five runs. "
                "The two retained snapshots differ in raw bytes and have identical normalized forcing for the dates used.",
                "- All five observer hosts reported clean source status for S2.",
            ])
        lines.append("")
    lines.extend(["## Ambiguities","",
                  "- S1 Q1. J7 gives the staged declaration when a view has no positive worker operation for that operand. "
                  "The strict reading leaves that declared-only origin unknown.",
                  "- S2 Q1. J5 joins the common path text to the declared current staged file in the generous reading. "
                  "Under strict object identity the pathname does not establish a version.",
                  "- S1 Q2. A missing date has no preparation action. Treating the eight-date declaration as eight preparation units "
                  "would count two false staged declarations per run, but those units are ineligible under v3.",""])
    return "\n".join(lines),counts


def evidence_excerpts(answers: list[Record], all_records: list[Record], raw_by_run: dict) -> list[Record]:
    captured={evidence_id(r):r for r in all_records
              if r["kind"] in {"worker_open","worker_socket","worker_dns"}}
    results=[]
    for row in answers:
        for u in row["units"]:
            if u["score"] not in {"correct","wrong"}:
                continue
            decoded=[]
            for ref in u["evidence"]:
                key=tuple(ref.get(k) for k in ("file","member","record"))
                record=captured.get(key)
                if record:
                    decoded.append(dict(record["evidence"],decoded={k:v for k,v in record.items() if k!="evidence"}))
                elif ref.get("record") and "/white-lion-login.tar.gz" in ref["file"]:
                    scenario=row["scenario"]
                    raw,pin,boot=raw_by_run[scenario]["white-lion-login"]
                    item=raw[ref["record"]]
                    decoded.append(dict(ref,source_sha256=pin,decoded=dict(
                        boot_id=boot,pid=item.tgid,path=item.input_path.decode(errors="backslashreplace"),
                        device=[item.device_major,item.device_minor],inode=item.inode,mount_id=item.mount_id,
                        flags=item.flags,result=item.result,entry_ns=item.entry_boot_ns,exit_ns=item.exit_boot_ns)))
            results.append(dict(scenario=row["scenario"],run_id=row["run_id"],question=row["question"],view=row["view"],
                                unit=u["unit"],score=u["score"],evidence=u["evidence"],truth_evidence=u["truth_evidence"],
                                native_records=decoded,
                                note=None if decoded else "Ordinary or declared evidence. This answer cites no native record."))
    return results


def json_bytes(value: object) -> bytes:
    return (json.dumps(value,indent=2,sort_keys=True)+"\n").encode()


def replay(destination: Path) -> None:
    inputs={}
    review=Path("review/isc27_v4")
    for name in ("contract","prompt"):
        receipt=review/f"{name}.sha256"
        expected,index=receipt.read_text().strip().split("  ")
        raw=Path(index).read_bytes()
        if digest(raw)!=expected:
            raise ValueError(f"{name} differs from the frozen pin")
        inputs[index]=expected
        inputs[str(receipt)]=digest(receipt.read_bytes())
    original=Path("docs/ambit/isc_view_questions_v2.json")
    assert digest(original.read_bytes())=="135fd8d67b9f10591b6d871197cb6cef3a3a7b056bd58c220068715baf2c710a"
    inputs[str(original)]=digest(original.read_bytes())
    runs, answers, all_records = [], [], []
    raw_by_run={}
    for scenario in ("s1","s2"):
        root=Path("temp")/f"ambit-worker-profiles-isc-{scenario}"
        cases=read(root/"ordinary/controller-result.json",inputs)["cases"]
        official=[row for row in cases if row["case"]!="qualification"]
        assert len(official)==5
        full,health,raw_files=native_rows(root,official,scenario,inputs)
        all_records+=full
        raw_by_run[scenario]=raw_files
        runs.extend(run_rows(scenario,root,health,cases))
        for case in official:
            folder=root/"ordinary"/case["case"]
            unit_jobs={job_id(case,scenario)}
            if scenario=="s2":
                unit_jobs.add(case["staging"]["job_id"])
            eligible=[r for r in full if r["job"] in unit_jobs]
            limits=[f"{host} {name} has {status} capture." for host,states in health.items()
                    for name,status in states.items() if status!="clean"]
            for view in VIEWS:
                projected=mask(eligible,view)
                sections={}
                if scenario=="s1":
                    q1,q2,named=s1_units(view,case,folder,eligible,projected,raw_files,health,inputs)
                    sections.update(Q1=q1,Q2=q2)
                    q5=unit(case["job_id"],None,None,"unknown",[locator(folder/"result.json")],[],
                            reason="The fixed control supplies named-operation truth only, not an exhaustive external oracle.")
                    job_full=[r for r in eligible if r["job"]==case["job_id"]]
                    sections["Q5"]=[q5]
                else:
                    sections["Q1"]=s2_units(view,case,folder,projected,health)
                for question,units in sections.items():
                    unit_scores={u["score"] for u in units}
                    labels={u["label"] for u in units}
                    row_score=next((s for s in ("wrong","unknown","correct","not_applicable") if s in unit_scores),
                                   "not_applicable")
                    row_label=next((s for s in ("unknown","declared","resolved","not_applicable") if s in labels),
                                   "not_applicable")
                    entry=dict(scenario=scenario,run_id=case["run_id"],question=question,view=view,units=units,
                               label=row_label,score=row_score,value=[u["value"] for u in units],
                               evidence=[ref for u in units for ref in u["evidence"]],
                               coverage_limits=limits,telemetry="not emulated" if view in {"V1","V2","V4"} else None)
                    if question=="Q5":
                        entry["witnessed_inventory"]=inventory(projected,job_full)
                        entry["scoped_named_operations"]=named
                    answers.append(entry)
    summary,counts=summarize(answers,runs)
    products={"runs.json":json_bytes(dict(schema=SCHEMA,rows=runs)),
              "answers.json":json_bytes(dict(schema=SCHEMA,rows=answers,counts=counts)),
              "evidence_excerpts.json":json_bytes(dict(schema=SCHEMA,rows=evidence_excerpts(answers,all_records,raw_by_run))),
              "summary.md":summary.encode()}
    if len(products["answers.json"])>10_000_000:
        products["answers.json.gz"]=gzip.compress(products.pop("answers.json"),mtime=0)
    destination.mkdir(parents=True,exist_ok=False)
    for name,payload in products.items():
        (destination/name).write_bytes(payload)
    (destination/"receipt.json").write_bytes(json_bytes(dict(schema=SCHEMA,inputs_sha256=inputs,
        outputs_sha256={name:digest(payload) for name,payload in products.items()},
        code_sha256={str(path):digest(path.read_bytes()) for path in (Path(__file__),Path(__file__).with_name("isc_view_first_test.py"))})))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("destination",type=Path)
    replay(cli.parse_args().destination)
