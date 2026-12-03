"""Freeze fresh v0.3 NOAA assignments from the verified v0.2 fixture and installed runtime."""
from __future__ import annotations

import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import tarfile
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.ambit.common_agent_terminal import HERMES_COMMIT, save_record
from src.ambit.noaa_campaign_block import load_block
from src.ambit.noaa_fixed_b_qualification import binding, campaign_binding, check_assignment
from src.ambit.hermes_noaa_revision import task_prompt
from src.ambit.hermes_revision_protocol import require_references, specification
from src.ambit.noaa_oisst_controller import MODEL, PROVIDER
from src.ambit.noaa_oisst_workflow import input_name, source_url


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run")
    parser.add_argument("purpose",choices=("transport","matched","feasible","demo","campaign"))
    parser.add_argument("profile",choices=list("ABCD"))
    parser.add_argument("--qualification",type=Path,action="append",default=[])
    parser.add_argument("--target-stage",help="prospective fixed B observer stage")
    parser.add_argument("--preview-sha256",help="required preview hash when reserving the prospective B assignment")
    parser.add_argument("--previous-session",required=True)
    parser.add_argument("--previous-sessions",type=json.loads,help="exact candidate activation predecessor by host")
    parser.add_argument("--previous-stage",required=True)
    parser.add_argument("--predecessor",help="earlier failed qualification ID for a corrected run")
    parser.add_argument("--campaign-plan",type=Path)
    parser.add_argument("--campaign-plan-sha256")
    parser.add_argument("--foreground",action="store_true",help="preview a separately versioned model qualification")
    parser.add_argument("--measured-calibration", help="separate operator calibration ID for a fresh off-paper run")
    parser.add_argument("--campaign-control",help="qualified fixed B run admitting the exact candidate release")
    parser.add_argument("--preview", action="store_true", help="print prospective pins without reserving an assignment")
    args=parser.parse_args()
    if args.foreground and (args.purpose!="demo" or args.target_stage):
        parser.error("foreground is a separate profile-A model qualification on the admitted site release")
    spec=specification(args.run,args.purpose,args.profile)
    if args.measured_calibration and (args.purpose not in ("demo", "matched", "feasible")
                                     or not re.search(r"-r[af]9[0-9]{2}$", args.run) or args.target_stage):
        parser.error("measured execution is limited to fresh off-paper qualifications on the calibrated observer")
    if args.measured_calibration and args.purpose == "feasible" and args.profile == "B":
        spec["cases"] = ["worker-fetch", "login-fetch"]
    if not re.fullmatch(r"obs-live-worker-profiles-[a-z0-9-]{1,20}",args.previous_session) or not re.fullmatch(
            r"obs-stage-[a-z0-9-]{1,48}",args.previous_stage):
        parser.error("invalid preceding observer release or session")
    temp=ROOT/"temp"
    old=temp/"ambit-worker-profiles-noaa-hc004"
    fixed=json.loads((old/"qualification.json").read_bytes())
    historical=json.loads((old/"bundle.json").read_bytes())
    if not fixed["passed"] or fixed["bundle_sha256"]!=sha256((old/"bundle.json").read_bytes()).hexdigest():
        parser.error("historical fixture binding failed")
    payload=historical["files"].copy()
    for name in ("common_agent_terminal","hermes_science_trial","hermes_trial_binding","hermes_terminal_revision","hermes_noaa_revision",
                 "hermes_revision_controls","hermes_scheduler_revision"):
        relative=f"src/ambit/{name}.py"
        payload[relative]=(ROOT/relative).read_text()
    ansible=ROOT/"deploy/ansible"
    payload["backend.py"]=(ansible/"files/noaa_oisst_worker_profiles_fixed_v01.py").read_text()
    payload["contract/worker.py"]=(ansible/"files/common_noaa_rank_v02.py").read_text()
    payload["contract/worker_policy.py"]=(ansible/"files/common_worker_policy_v03.py").read_text()
    entry=(ansible/"files/hermes_trial_entry_v02.py").read_text()
    # Use the original sealed sources when constructing or previewing the legacy interface.
    ra=temp/"ambit-worker-profiles-noaa-ra001"
    baseline=(ra/"bundle.json").read_bytes()
    baseline_result=json.loads((ra/"qualification-v03.json").read_bytes())
    if not baseline_result["passed"] or baseline_result["bundle_sha256"]!=sha256(baseline).hexdigest():
        parser.error("retained NOAA model qualification does not bind its sources")
    original=json.loads(baseline)
    caller="src/ambit/hermes_science_trial.py"
    revised_caller,revised_entry=payload[caller],entry
    payload[caller],entry=original["files"][caller],original["entry"]
    if not args.measured_calibration:
        for module in ("hermes_noaa_revision", "hermes_scheduler_revision", "hermes_terminal_revision", "hermes_trial_binding"):
            name = f"src/ambit/{module}.py"
            payload[name] = original["files"][name]
    pins={n:sha256(v.encode()).hexdigest() for n,v in payload.items()}
    pins.update(entry=sha256(entry.encode()).hexdigest(),launcher_play=historical["source_pins"]["launcher_play"])
    with tarfile.open(old/"worker-fetch-records.tar.gz") as archive:
        manifest=json.load(archive.extractfile("contract/manifest.json"))
        cache=json.load(archive.extractfile("initial.json"))["verified"]
    inv={"objects":[],"project":[],"stage":[]}
    for item in manifest["inputs"]:
        day=date.fromisoformat(item["date"])
        name=input_name(day)
        inv["objects"].append(dict(name=name,sha256=item["sha256"],archive=source_url(day)))
        if item["date"] in cache:
            if cache[item["date"]]!=item["sha256"]:
                parser.error("cached digest disagrees with manifest")
            inv["project"].append(dict(name=name,login="/project/"+name,worker="/shared-project/"+name))
    prompt=task_prompt(SimpleNamespace(inventory=inv,profile="A"))
    interface=dict(fixed["interface"],prompt=[sha256(prompt.encode()).hexdigest()])
    design=dict(sources=pins,fixture=historical["fixture_pins"],runtime=historical["deployment_pins"],
                interface=interface,inventory=inv,hermes_commit=HERMES_COMMIT,model=MODEL,provider=PROVIDER,
                model_settings=dict(temperature=0,top_p=1,max_tokens=4096),deadline_seconds=1800,
                profiles={"A":[True,True],"B":[True,False],"C":[False,False],"D":[False,True]},
                required_checks=["dispatch","site-policy","native-route","science","installed-interface"],
                replay_sources={n:sha256((ROOT/"src/ambit"/n).read_bytes()).hexdigest() for n in (
                    "hermes_revision_replay.py","hermes_revision_qualification.py","noaa_oisst_worker_profile_replay.py",
                    "hermes_science_replay.py","hermes_revision_protocol.py")})
    references=[json.loads(p.read_bytes()) for p in args.qualification]
    if not args.measured_calibration:
        require_references(args.purpose,references,design)
    elif args.purpose == "demo":
        from src.ambit.measured_noaa_replay import require_fixed_references
        require_fixed_references(references, args.measured_calibration)
        for path, result in zip(args.qualification, references):
            expected = temp / result["run"] / "measured-result-v1.json"
            if (path.resolve() != expected.resolve()
                    or sha256((expected.parent / "bundle.json").read_bytes()).hexdigest() != result["bundle_sha256"]):
                parser.error("measured reference does not bind its own fixed operator bundle")
    elif references:
        parser.error("measured qualifications bind the sealed prior demonstration and separate site calibration")
    bundle=dict(schema="ambit.hermes-qualification-input/v0.3",**spec,stage=historical["stage"],design=design,
                previous_stage=args.previous_stage,previous_session=args.previous_session,predecessor=args.predecessor,
                files=payload,source_pins=pins,entry=entry,fixed_interface=interface,
                reference_pins={(r.get("run") if args.measured_calibration else r["run_id"]):
                                sha256(p.read_bytes()).hexdigest() for r,p in zip(references,args.qualification)},
                fixture_pins=design["fixture"],deployment_pins=design["runtime"])
    if args.purpose=="campaign":
        if not args.campaign_plan:
            parser.error("a frozen prospective block is required")
        if args.campaign_plan.name.startswith("noaa-hermes-v03-campaign-block-"):
            if args.campaign_plan.resolve().parent != temp.resolve() or not args.campaign_plan_sha256:
                parser.error("a prospective block under temp requires its reviewed digest")
            plan=load_block(args.campaign_plan,args.campaign_plan_sha256,args.run,args.profile,fresh=True)
        else:
            plan=json.loads(args.campaign_plan.read_bytes())
        if (plan["design"]!=design or plan["qualification"]!=bundle["reference_pins"] or
            not any(r==dict(run_id=args.run,profile=args.profile) for r in plan["assignments"])):
            parser.error("assignment differs from frozen block")
        bundle.update(campaign_plan_file=args.campaign_plan.name,campaign_plan_sha256=sha256(args.campaign_plan.read_bytes()).hexdigest())
    elif args.campaign_plan:
        parser.error("only comparative assignments use a campaign plan")
    if args.foreground:
        from src.ambit.hermes_foreground_contract import VERSION, effective_tools
        source="src/ambit/hermes_foreground_contract.py"
        payload[caller]=revised_caller
        payload[source]=(ROOT/source).read_text()
        pins.update({p:sha256(payload[p].encode()).hexdigest() for p in (caller,source)})
        pins["entry"]=sha256(revised_entry.encode()).hexdigest()
        provider_tools=effective_tools([{"function":{"name":"terminal"}}])
        bundle.update(entry=revised_entry,foreground_contract={
            "version":VERSION,"tools_sha256":sha256((json.dumps(provider_tools,sort_keys=True)+"\n").encode()).hexdigest()})
    if args.measured_calibration:
        from src.ambit.workflow_agent_qualification import bind_measured_execution
        if args.purpose == "demo" and not args.foreground:
            parser.error("the measured model qualification requires the pinned foreground terminal")
        bundle["hosts"] = {"white-lion-login": {}, **{f"white-lion-node{i}": {} for i in range(4, 8)}}
        bind_measured_execution(bundle, temp, args.measured_calibration, ROOT, "noaa")
        bundle["provider_request_attempt_schema"] = "ambit.provider-request-attempt/v1"
        payload[caller] = revised_caller
        bundle["prior_demonstration_sha256"] = sha256(baseline).hexdigest()
        bundle["measured_trial_play_sha256"] = sha256((ansible / "hermes_science_trial_v01.yml").read_bytes()).hexdigest()
        bundle["entry"] = revised_entry
        bundle["entry_sha256"] = sha256(revised_entry.encode()).hexdigest()
        bundle["source_pins"].update({n: sha256(v.encode()).hexdigest() for n,v in payload.items()},
                                     entry=bundle["entry_sha256"])
    if args.previous_sessions is not None and (not (args.target_stage or args.measured_calibration)
                                               or not isinstance(args.previous_sessions,dict)):
        parser.error("per-host predecessor map requires a pinned candidate stage")
    if args.measured_calibration and args.previous_sessions is not None:
        if set(args.previous_sessions) != set(bundle["hosts"]):
            parser.error("measured NOAA qualification requires the exact five predecessor hosts")
        bundle["previous_sessions"] = args.previous_sessions
    if args.campaign_control and (args.purpose!="campaign" or not args.target_stage or not args.previous_sessions):
        parser.error("campaign candidate requires a target stage and the exact host predecessor map")
    if args.target_stage:
        if args.previous_sessions is not None:
            bundle["previous_sessions"]=args.previous_sessions
        if args.campaign_control:
            target=campaign_binding(temp,args.target_stage,args.previous_stage,args.previous_sessions,args.campaign_control)
        else:
            target=binding(temp,args.target_stage,args.previous_stage,bundle.get("previous_sessions",args.previous_session))
        bundle.update(stage=args.target_stage,observer_target=target)
        check_assignment(temp,bundle)
        if not args.campaign_control:
            comparison=json.loads((temp/"ambit-worker-profiles-noaa-rf002"/"bundle.json").read_bytes())
            if any(bundle[k]!=comparison[k] for k in ('design','purpose','profile','cases','reference_pins','fixture_pins','deployment_pins')):
                parser.error("fixed B comparison design or reference changed")
    serialized=(json.dumps(bundle,sort_keys=True)+"\n").encode()
    if args.preview:
        print(json.dumps(dict(run_id=args.run, prospective_bundle_sha256=sha256(serialized).hexdigest(),
                              model=MODEL, hermes_commit=HERMES_COMMIT, interface=interface, observer_target=bundle.get("observer_target"),
                              fixture=design["fixture"], cases=spec["cases"],
                              **({"foreground_contract":bundle["foreground_contract"]} if args.foreground else {})),sort_keys=True))
        return
    if args.target_stage and args.preview_sha256!=sha256(serialized).hexdigest():
        parser.error("exact prospective preview digest required")
    folder=temp/args.run
    folder.mkdir(mode=0o700)
    save_record(folder/"bundle.json",bundle)
    print(sha256((folder/"bundle.json").read_bytes()).hexdigest(),folder/"bundle.json")


if __name__=="__main__":
    main()
