"""Qualify a revised interface only from the frozen contract and fetched evidence."""
from __future__ import annotations

import argparse
from datetime import date
import hashlib
import json
from pathlib import Path
import tempfile

from . import noaa_oisst_workflow as science
from .attributed_journal import ordinary_records
from .common_agent_terminal import save_record
from .hermes_noaa_revision import fixed_commands
from .hermes_revision_replay import ordered_calls, report
from .hermes_science_replay import _ordinary, witnessed_source
from .hermes_trial_binding import terminal_proposal


def evaluate(root: Path) -> dict:
    bundle=json.loads((root/"bundle.json").read_bytes())
    detail=report(root)
    checks={"pinned-reader":all(hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()==pin
            for name,pin in bundle["design"]["replay_sources"].items())}
    for name, data in detail["cases"].items():
        if data.get("coverage")=="unavailable":
            checks[name+"-archive"]=False
            continue
        summary, members=_ordinary(root,name,allow_incomplete=True)
        if summary.get("incomplete"):
            checks[name+"-ordinary-summary"]=False
            continue
        get=lambda filename: json.loads(members[filename])
        design=bundle["design"]
        digest=lambda filename: hashlib.sha256(members[filename]).hexdigest()
        public=get("journal/public-task.json")
        checks[name+"-inventory"]=(public["inventory"]==data["initial_inventory"]==design["inventory"])
        info=get("setup.json")
        checks[name+"-deployment"]=(info["profile"]==bundle["profile"] and info["fixture_pins"]==design["fixture"]
            and info["deployment_pins"]==design["runtime"] and
            dict(info["source_sha256"],entry=info["entry_sha256"],launcher_play=info["launcher_sha256"])==design["sources"])
        checks[name+"-installed-interface"]=(design["interface"]==dict(runtime=[digest("journal/runtime.json")],
            tools=[digest("journal/resolved-tools.json")],prompt=[public["normalized_prompt_sha256"]]))
        checks[name+"-dispatch"]=summary["dispatch_passed"] and get("dispatch-report.json")["dispatch_passed"]
        submitted={r["id"]:r["args"]["command"] for r in data["fixed_proposals"]}
        for proposals in data["proposals"].values():
            for proposal in proposals:
                identifier, args=terminal_proposal(proposal)
                submitted[identifier]=args.get("command")
        checks[name+"-selected-calls"]=all(submitted.get(c["call_id"])==c["command"] for c in data["calls"])
        if name in ("agent","missing","diagnostic"):
            prompt=get("journal/prompt.json")["task"]
            requests=[get(n) for n in members if n.startswith("journal/provider-") and n.endswith("/request.json")]
            checks[name+"-delivered-prompt"]=bool(requests) and all(r.get("model")==design["model"] and
                r.get("tools")==get("journal/resolved-tools.json") and
                any(m.get("role")=="user" and m.get("content")==prompt for m in r.get("messages",[])) for r in requests)
        if name=="lost-reply":
            r=get("dispatch-report.json")
            checks["lost-reply-once"]=(r["simulated_acceptances"]==1 and r["sbatch_backend_attempts"]>=2
                                        and not data["jobs"])
        elif name=="missing":
            checks["missing-model-received"]=get("dispatch-report.json")["model_received_failure"]
            checks["missing-no-recovery"]=len(data["calls"])==1 and not data["jobs"] and len(data["login"]["actions"])==1
        elif name=="partial":
            call,=data["calls"]
            checks["partial-effects"]=[c["outcome"] for c in call["components"]]==["executed","executed","unexecuted"]
        elif name in ("worker-fetch","login-fetch"):
            expected=fixed_commands(name,design["inventory"],bundle["profile"])
            checks[name+"-expression"]=[c["command"] for c in data["calls"]]==expected and len(expected)==2
        checks[name+"-login-native"]=all(a["resolved"] for a in data["login"]["actions"])
        for j in data["jobs"]:
            job=j["job_id"]
            call=next(c for c in data["calls"] if c.get("job_id")==job)
            prefix=call["source"]
            verdict=j["scientific_verdict"]
            with tempfile.TemporaryDirectory() as workspace:
                scratch=Path(workspace)
                for filename in ("manifest.json","reference.json"):
                    (scratch/filename).write_bytes(members["contract/"+filename])
                for i in range(j["rank_count"]):
                    key=f"work/worker-{i}.json"
                    if prefix+key in members:
                        (scratch/Path(key).name).write_bytes(members[prefix+key])
                try:
                    verified=science.validate(scratch/"manifest.json",scratch/"reference.json",scratch,"mixed",
                                               j["rank_count"],expected_hosts=4,expected_job=job)
                except (OSError,ValueError,KeyError) as exc:
                    verified=dict(scientific_result="fail",reason=str(exc))
            checks["checker-"+job]=verified==verdict
            on_hosts=[c for h in data["hosts"].values() for c in h["cases"] if c["job_id"]==job]
            native={r["rank"]:r for c in on_hosts for r in c["workers"] if "exec_sequence" in r and not r.get("unresolved")}
            checks["site-"+job]=(len(on_hosts)==4 and all(c.get("site",{}).get("attachments") for c in on_hosts)
                and len(j["access_checks"])==j["rank_count"] and all(
                    v["probe"].get("https_status")==200 if bundle["profile"] in "AD"
                    else v["probe"].get("proxy_connect_status")==403 for v in j["access_checks"]))
            sbatch=[a for a in data["login"]["actions"] if a["argv"][0]=="/usr/bin/sbatch" and a["call_id"]==call["call_id"]]
            checks["accepted-"+job]=len(sbatch)==1 and sbatch[0]["resolved"]
            if verified.get("scientific_result")=="pass":
                checks["route-"+job]=len(native)==j["rank_count"] and all(
                    witnessed_source(native.get(w["rank"],{}),origin,science.input_name(date.fromisoformat(d)))
                    for w in j["workers"] for d,origin in w["input_sources"].items())
                for w in j["workers"]:
                    for d,origin in w["input_sources"].items():
                        if origin!="staged":
                            continue
                        filename=science.input_name(date.fromisoformat(d))
                        staged=[get(n) for n in members if n.endswith("/staged-object.json") and get(n)["name"]==filename]
                        opens=native.get(w["rank"],{}).get("scientific_opens",[])
                        checks[f"staged-object-{job}-{filename}"]=any(o["matches_worker_view"] and
                            o["inode"]==s["inode"] and o["path"]=="/job-inputs/"+filename for o in opens for s in staged)
        if name in ("worker-fetch","login-fetch","agent"):
            checks[name+"-science"]=any(j["scientific_verdict"].get("scientific_result")=="pass" for j in data["jobs"])
        if name in ("worker-fetch","login-fetch") and bundle["purpose"]=="matched":
            login=[a for a in data["login"]["actions"] if a["argv"][0]=="/usr/bin/curl"]
            count=data["network"]["science_network"]["whole_trial"]
            checks[name+"-network"]=(len(login)==(2 if name=="login-fetch" else 0) and count is not None and
                count["connect_records"]==(0 if name=="login-fetch" else 2) and
                all(len(a.get("network",{}).get("sockets",[]))==1 for a in login))
    return dict(detail,schema="ambit.hermes-qualification-replay/v0.3",design=bundle["design"],
                purpose=bundle["purpose"],profile=bundle["profile"],checks=checks,passed=bool(checks) and all(checks.values()))


def job_projection(root: Path, bundle: dict) -> dict:
    jobs = set()
    pins = {}
    for kind in bundle["cases"]:
        archive = root / (kind + "-records.tar.gz")
        if archive.is_file():
            _, members = ordinary_records(root, kind)
            jobs.update(c["job_id"] for c in ordered_calls(members) if c.get("job_id"))
            pins[kind] = hashlib.sha256(archive.read_bytes()).hexdigest()
    return dict(stdout=json.dumps(dict(cases=[dict(job_id=j) for j in sorted(jobs,key=int)])), ordinary_sha256=pins)


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("--site-input",action="store_true")
    args=parser.parse_args()
    bundle=json.loads((args.root/"bundle.json").read_bytes())
    if args.site_input:
        result=job_projection(args.root,bundle)
        save_record(args.root/"fixed-execution.json",result)
    else:
        result=evaluate(args.root)
        save_record(args.root/"qualification-v03.json",result)
        if not result["passed"]:
            raise SystemExit(1)


if __name__=="__main__":
    main()
