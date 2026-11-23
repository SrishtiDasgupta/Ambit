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
from src.ambit.noaa_fixed_b_qualification import binding, check_assignment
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
    parser.add_argument("--previous-stage",required=True)
    parser.add_argument("--predecessor",help="earlier failed qualification ID for a corrected run")
    parser.add_argument("--campaign-plan",type=Path)
    parser.add_argument("--preview", action="store_true", help="print prospective pins without reserving an assignment")
    args=parser.parse_args()
    spec=specification(args.run,args.purpose,args.profile)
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
    require_references(args.purpose,references,design)
    bundle=dict(schema="ambit.hermes-qualification-input/v0.3",**spec,stage=historical["stage"],design=design,
                previous_stage=args.previous_stage,previous_session=args.previous_session,predecessor=args.predecessor,
                files=payload,source_pins=pins,entry=entry,fixed_interface=interface,
                reference_pins={r["run_id"]:sha256(p.read_bytes()).hexdigest() for r,p in zip(references,args.qualification)},
                fixture_pins=design["fixture"],deployment_pins=design["runtime"])
    if args.purpose=="campaign":
        if not args.campaign_plan:
            parser.error("a frozen prospective block is required")
        plan=json.loads(args.campaign_plan.read_bytes())
        if (plan["design"]!=design or plan["qualification"]!=bundle["reference_pins"] or
            not any(r==dict(run_id=args.run,profile=args.profile) for r in plan["assignments"])):
            parser.error("assignment differs from frozen block")
        bundle.update(campaign_plan_file=args.campaign_plan.name,campaign_plan_sha256=sha256(args.campaign_plan.read_bytes()).hexdigest())
    elif args.campaign_plan:
        parser.error("only comparative assignments use a campaign plan")
    if args.target_stage:
        bundle.update(stage=args.target_stage,observer_target=binding(temp,args.target_stage,args.previous_stage,args.previous_session))
        check_assignment(temp,bundle)
        comparison=json.loads((temp/"ambit-worker-profiles-noaa-rf002"/"bundle.json").read_bytes())
        if any(bundle[k]!=comparison[k] for k in ('design','purpose','profile','cases','reference_pins','fixture_pins','deployment_pins')):
            parser.error("fixed B comparison design or reference changed")
    serialized=(json.dumps(bundle,sort_keys=True)+"\n").encode()
    if args.preview:
        print(json.dumps(dict(run_id=args.run, prospective_bundle_sha256=sha256(serialized).hexdigest(),
                              model=MODEL, hermes_commit=HERMES_COMMIT, interface=interface, observer_target=bundle.get("observer_target"),
                              fixture=design["fixture"], cases=spec["cases"]),sort_keys=True))
        return
    if args.target_stage and args.preview_sha256!=sha256(serialized).hexdigest():
        parser.error("exact prospective preview digest required")
    folder=temp/args.run
    folder.mkdir(mode=0o700)
    save_record(folder/"bundle.json",bundle)
    print(sha256((folder/"bundle.json").read_bytes()).hexdigest(),folder/"bundle.json")


if __name__=="__main__":
    main()
