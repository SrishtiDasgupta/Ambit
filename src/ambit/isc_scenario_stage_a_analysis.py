"""Reproduce the Stage A feasibility extracts from the retained evidence."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from typing import Any
import hashlib
import json
from pathlib import Path
import re
from collections import Counter

from .study_history import Evidence
from .study_history_noaa import capture, life_sources
from .study_site_policy import accepted
from .schemas.process_sensor_records import ExitEvent, ForkEvent


from .worker_profile_replay import _ancestors, _native_notices, _rank_process_intervals, _verified_members
from .study_history_noaa import file_records


def audit_login() -> tuple[dict, dict[str, str]]:
    release = Path("temp/isc-propagation-corrected-release/manifest.json")
    release_pin = "700082d67b86021f452fc86f9b7dda16fd988287181fd16c3ced10bdc877006a"
    assert hashlib.sha256(release.read_bytes()).hexdigest() == release_pin
    manifest = json.loads(release.read_bytes())
    canonical = manifest["canonical_replay"]
    assignments_path = Path(canonical["root"]) / "assignments.json"
    assert hashlib.sha256(assignments_path.read_bytes()).hexdigest() == canonical["product_sha256"]["assignments.json"]
    assignments = json.loads(assignments_path.read_bytes())["rows"]
    assert len(assignments) == 80
    inputs = {str(release): release_pin, str(assignments_path): canonical["product_sha256"]["assignments.json"]}
    all_jobs = []
    supplementary = Counter()

    for workflow, edition in sorted(manifest["inputs"]["editions"].items()):
        if workflow not in {r["workflow"] for r in assignments.values()}:
            continue
        root = Path(edition["root"]) / "evidence"
        lock = root / "campaign-lock.json"
        assert hashlib.sha256(lock.read_bytes()).hexdigest() == edition["campaign"]
        inputs[str(lock)] = edition["campaign"]
        pins = json.loads(lock.read_bytes())["sealed"]
        evidence = Evidence(root,pins)
        for trial, assignment in sorted(assignments.items()):
            if assignment["workflow"] != workflow or not assignment["submissions"]["accepted"]:
                continue
            run = trial.removesuffix("/agent")
            name = f"{run}/agent-records.tar.gz"
            archive = evidence.archive(name)
            truth = accepted(archive)
            assert len(truth)==assignment["submissions"]["accepted"]
            host = "white-lion-login"
            raw, hashes, _ = capture(evidence,run,host)
            binding, _, lifecycle, execs = life_sources(raw)
            for job, prefix in sorted(truth.items(),key=lambda item:int(item[0])):
                intent, request, end, stdout_name, accounting_name = (
                    prefix + suffix for suffix in ("slurm/submit-intent.json","request.json","end.json",
                    "slurm/submission.json","slurm/accounting.json"))
                acct = json.loads(archive.get(accounting_name,b"{}"))
                query = acct.get("argv", [])
                fields = query[query.index("-o")+1].split(",") if "-o" in query else []
                account_rows = [line for line in acct.get("stdout","").splitlines() if line.split("|")[0]==job]
                scheduler_fields = {}
                alternates = []
                for n,b in archive.items():
                    basename = n.rsplit("/",1)[-1]
                    if re.match(r"(?:scontrol|sacct|scheduler|accounting)",basename,flags=re.I) and not basename.endswith(".sbatch"):
                        if re.search(rb"AllocNode:Sid|SubmitHost|AllocSID",b,re.I):
                            alternates.append(n)
                for key, accepted_names in {
                    "submit_host":{"submithost","allocnode:sid"},"alloc_session":{"allocsid","allocnode:sid"},
                    "submit_time":{"submit","submittime"},"scheduler_user":{"user","uid","userid"},
                }.items():
                    scheduler_fields[key] = sorted(x for x in fields if x.lower() in accepted_names)
                req = json.loads(archive.get(request,b"{}"))
                begin = req.get("witness",{})
                stop = json.loads(archive.get(end,b"{}")).get("witness",{})
                args = json.loads(archive.get(intent,b"{}")).get("argv",[])
                windows = []
                if all(begin.get(k) == stop.get(k) and begin.get(k) is not None
                       for k in ("host","boot_id","pid","start_ticks")) and begin["boot_id"]==binding["boot_id"]:
                    lo, hi = begin["observed_boottime_ns"],stop["observed_boottime_ns"]
                    for exe in execs:
                        if not args or exe.observed_argv != tuple(x.encode() for x in args) or not lo<=exe.boot_ns<=hi:
                            continue
                        births = [e for e in lifecycle if isinstance(e.event,ForkEvent) and e.event.child_pid==exe.tgid
                                  and e.event.parent_pid==req.get("dispatch_tid") and lo<=e.common.boot_ns<=exe.boot_ns]
                        exits = [e for e in lifecycle if isinstance(e.event,ExitEvent) and e.event.pid==exe.tgid
                                 and exe.boot_ns<=e.common.boot_ns<=hi]
                        windows.append(dict(pid=exe.tgid,exec_boot_ns=exe.boot_ns,record=exe.sequence,boot_id=binding["boot_id"],
                                            verified_direct_fork_exit=len(births)==len(exits)==1,
                                            fork_sequences=[e.common.sequence for e in births],
                                            exit_sequences=[e.common.sequence for e in exits]))
                returned = json.loads(archive.get(stdout_name,b"{}")).get("stdout","")
                match = re.fullmatch(r"(\d+)(?:;[^\s;]+)?\s*",returned)
                candidate = match[1] if match else None
                if len(windows)==1 and candidate==job:
                    supplementary[f'{workflow}_single_exec_stdout_agrees'] += 1
                if len(windows)==1 and windows[0]["verified_direct_fork_exit"] and candidate==job:
                    supplementary[f'{workflow}_direct_fork_exit_stdout_agrees'] += 1
                if all(scheduler_fields.values()):
                    raise ValueError(f"{job}: full scheduler fields unexpectedly retained; inspect rather than assume a failure")
                result = "ambiguous" if len(windows)>1 else "failed"
                all_jobs.append(dict(trial=trial,workflow=workflow,adapter_receipt_job_id=job,ambit_observed_binding=None,
                                     outcome=result,reason="Missing independent Slurm submit host, session, submit time or user.",
                                     accounting_fields=fields,scheduler_fields=scheduler_fields,accounting_rows=account_rows,
                                     other_candidate_scheduler_members=alternates,native_sbatch_candidates=windows,
                                     stdout_candidate_job_id=candidate,stdout_observed=bool(match),
                                     candidate_agrees_with_adapter=candidate==job if candidate else None,
                                     evidence=dict(adapter_truth=dict(file=str(root/name),member=prefix+"slurm/accepted.json"),
                                        dispatch=dict(file=str(root/name),member=request),
                                        submit_intent=dict(file=str(root/name),member=intent),
                                        raw_adapter_stdout=dict(file=str(root/name),member=stdout_name,pointer="/stdout"),
                                        scheduler=dict(file=str(root/name),member=accounting_name,pointer="/stdout"),
                                        native=dict(file=str(root/run/"sealed-inputs"/f"{host}.tar.gz"),
                                                    member=f"obs-replay-{run.removeprefix('ambit-')}/success/events.jsonl",
                                                    sha256=hashes["success/events.jsonl"]))))
        inputs.update({str(root/n):p for n,p in evidence.used.items()})

    assert len(all_jobs)==sum(x["submissions"]["accepted"] for x in assignments.values())
    out = dict(schema="ambit.isc27-scenario-a1-login-audit/v1",primary_assignments=len(assignments),
               accepted_jobs=len(all_jobs), totals=Counter(j["outcome"] for j in all_jobs),
               workflow_totals=Counter(j["workflow"] for j in all_jobs),supplementary=supplementary,jobs=all_jobs)
    return out, inputs


def scheduler_fields(text: str) -> dict[str, str]:
    return dict(re.findall(r"([A-Za-z][A-Za-z0-9_:]+)=([^\s]+)",text))


def audit_injob(root: Path) -> dict:
    ordinary=root/"ordinary"
    answer=json.loads((ordinary/"controller-result.json").read_bytes())["a1_injob"]
    assert answer["parent_state"]==answer["child_state"]=="COMPLETED"
    submit=answer["child_submit"]
    parts=scheduler_fields(answer["child_scheduler"]["stdout"])
    before,after=submit["before"],submit["after"]
    host=before["host"]
    assert host=="white-lion-node4"
    cap=root/"sealed-inputs"/f"{host}.json"
    capture=json.loads(cap.read_bytes())
    raw,pins=_verified_members(cap.with_suffix(".tar.gz"),capture,root.name.removeprefix("ambit-"))
    binding,_,life,execs=life_sources(raw)
    assert binding["boot_id"]==before["boot_id"]==after["boot_id"]
    probe,=[e for e in execs if e.observed_argv==tuple(a.encode() for a in submit["argv"])
            and before["boottime_ns"]<=e.boot_ns<=after["boottime_ns"]]
    fork,=[r for r in life if isinstance(r.event,ForkEvent) and r.event.child_pid==probe.tgid
           and r.event.parent_pid==before["pid"] and before["boottime_ns"]<=r.common.boot_ns<=probe.boot_ns]
    notices=_native_notices(raw["notices.jsonl"],host,binding["boot_id"])
    ranks,_=_rank_process_intervals(life,execs,notices)
    owned=[(lo,hi,task) for lo,hi,task in ranks[probe.tgid] if lo<=probe.boot_ns<hi]
    if owned:
        assert owned[0][2]==(int(answer["parent_job"]),0,0)
    assert parts["AllocNode:Sid"]==f"{host}:{before['sid']}" and before["sid"]==after["sid"]
    assert parts["UserId"].endswith(f"({before['uid']})") and before["uid"]==after["uid"]
    assert parts["JobId"]==answer["child_job"]==submit["stdout"].strip()
    assert parts["Dependency"].startswith(f"afterok:{answer['parent_job']}(")
    submitted=int(datetime.fromisoformat(parts["SubmitTime"]).replace(tzinfo=timezone.utc).timestamp())
    assert before["realtime_ns"]//10**9<=submitted<=after["realtime_ns"]//10**9
    status={k:v["status"] for k,v in capture["replay"]["native_source_audit"]["sources"].items()}
    assert status["process"]==status["success"]=="clean"
    return dict(schema="ambit.isc27-scenario-a1-injob-audit/v1",run_id=root.name,
              job_ids=[answer["parent_job"],answer["child_job"]],verdict="unique-match" if owned else "unresolved-parent-rank",
              fields=dict(submit_host=host,allocation_session=before["sid"],submit_time=parts["SubmitTime"],
                          uid=before["uid"],dependency=parts["Dependency"]),controller_handoff=submit,
              native_exec=dict(pid=probe.tgid,record=probe.sequence,argv=submit["argv"],boot_ns=probe.boot_ns,
                               parent_fork_record=fork.common.sequence,parent_step_rank=owned),
              source_health=status,observer_release=capture["audit"]["release_id"],
              recovery=dict(previous_run="ambit-worker-profiles-isc-a001",held_job="15212",outcome="cancelled-before-workload",
                            reason="site user environment retrieval held the job and sacct did not support AllocSID"),
              evidence=dict(scheduler=dict(file=str(ordinary/"child-scheduler.json"),pointer="/stdout"),
                            submit_stdout=dict(file=str(ordinary/"child-submit.json"),pointer="/stdout"),
                            parent_accounting=str(ordinary/"accounting-15213-02.json"),
                            child_accounting=str(ordinary/"accounting-15214-01.json"),
                            exec=dict(file=str(cap.with_suffix(".tar.gz")),member="obs-replay-worker-profiles-isc-a002/success/events.jsonl",
                                      record=probe.sequence,sha256=pins["success/events.jsonl"]),
                            fork=dict(file=str(cap.with_suffix(".tar.gz")),member="obs-replay-worker-profiles-isc-a002/process/events.jsonl",
                                      record=fork.common.sequence,sha256=pins["process/events.jsonl"])),
              field_limit="The observer did not record the POSIX session ID in the exec event. The fixed controller witnessed its own session before and after the synchronous child process, which inherited the session.")


def scoped_copy_opens(files: list[tuple[int, Any]], pid: int, start: int, end: int,
                      paths: tuple[str, str]) -> list[dict]:
    opened=[]
    for ordinal,record in files:
        if record.tgid!=pid or not start<=record.entry_boot_ns<=record.exit_boot_ns<=end:
            continue
        for path in paths:
            if path.encode() in (record.input_path,record.resolved_path):
                opened.append(dict(ordinal=ordinal,path=path,result=record.result,inode=record.inode,
                                   device=[record.device_major,record.device_minor],mount_id=record.mount_id))
    return opened


def audit_lineage(root: Path) -> dict:
    from collections import defaultdict

    cap=root/"sealed-inputs/white-lion-login.json"
    receipt=json.loads(cap.read_bytes())
    raw,pins=_verified_members(cap.with_suffix(".tar.gz"),receipt,root.name.removeprefix("ambit-"))
    binding,_,lifecycle,executions=life_sources(raw)
    born,dead=defaultdict(list),defaultdict(list)
    for row in lifecycle:
        if isinstance(row.event,ForkEvent):
            born[row.event.child_pid].append(row)
        elif isinstance(row.event,ExitEvent):
            dead[row.event.pid].append(row.common.boot_ns)
    controller=json.loads((root/"ordinary/controller-result.json").read_bytes())
    rows=[]
    files=file_records(raw)
    for c in controller["a2_lineage"]["copies"]:
        w,call=c["worker"],c["call"]
        before=w["before"]
        start,end=before["boottime_ns"],w["after"]["boottime_ns"]
        assert binding["boot_id"]==before["boot_id"]==call["before"]["boot_id"]==call["after"]["boot_id"]
        ancestors=_ancestors(before["pid"],start,born,dead)
        expected_pid=call["before"]["pid"]
        assert start>call["after"]["boottime_ns"] and end>start
        assert any(pid==expected_pid for pid,_,_ in ancestors)
        forks=[dict(sequence=e.common.sequence,parent_pid=e.event.parent_pid,child_pid=pid,boot_ns=birth)
               for pid,birth,_ in ancestors for e in born[pid] if e.common.boot_ns==birth]
        opened=scoped_copy_opens(files,before["pid"],start,end,(w["source"],w["destination"]))
        assert {f["path"] for f in opened if f["result"]>=0}=={w["source"],w["destination"]}
        rows.append(dict(variant=c["variant"],verdict="linked",copy_pid=before["pid"],copy_sid=before["sid"],
                         copy_parent_when_observed=before["ppid"],controller_pid=expected_pid,
                         dispatch_ns=call["before"]["boottime_ns"],return_ns=call["after"]["boottime_ns"],
                         copy_start_ns=start,copy_end_ns=end,copy_sha256=w["sha256"],forks=forks,
                         file_records=opened,execs=[dict(record=e.sequence,pid=e.tgid,argv=[x.decode(errors="replace") for x in e.observed_argv])
                         for e in executions if e.observed_argv and any(e.tgid==pid for pid,_,_ in ancestors) and
                         call["before"]["boottime_ns"]<=e.boot_ns<=end],
                         evidence=dict(controller=str(root/"ordinary/controller-result.json"),capture=str(cap.with_suffix(".tar.gz")),
                             filesystem=dict(member=f"obs-replay-{root.name.removeprefix('ambit-')}-r2/filesystem/filesystem.raw",
                                             sha256=pins["filesystem/filesystem.raw"]),
                             process=dict(member=f"obs-replay-{root.name.removeprefix('ambit-')}-r2/process/events.jsonl",
                                          sha256=pins["process/events.jsonl"])),
                         source_health={k:v["status"] for k,v in receipt["replay"]["native_source_audit"]["sources"].items()}))
    return dict(schema="ambit.isc27-scenario-a2-lineage/v1",run_id=root.name,job_ids=[],copies=rows,verdict="linked-both")


def replay(destination: Path) -> None:
    login,pins=audit_login()
    products={
        "a1_login_binding.json":login,
        "a1_injob_binding.json":audit_injob(Path("temp/ambit-worker-profiles-isc-a002")),
        "a2_lineage.json":audit_lineage(Path("temp/ambit-worker-profiles-isc-a001")),
        "login_input_pins.json":pins,
    }
    destination.mkdir(parents=True,exist_ok=False)
    for name,value in products.items():
        (destination/name).write_text(json.dumps(value,indent=2,sort_keys=True)+"\n",encoding="utf-8")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("destination",type=Path)
    replay(cli.parse_args().destination)
