"""Prepare the operator calibration or freeze five trajectory controls."""
from __future__ import annotations

import argparse
from datetime import date
import json
from pathlib import Path
import re
import sys
import tarfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.ambit.common_agent_terminal import save_record
from src.ambit.trajectory_science import CONTRACT, reference, check, pin
from src.ambit.trajectory_inputs import scripts, APP


def setup(reference_id: str) -> None:
    if not re.fullmatch("ambit-traj-reference-[0-9]{3}",reference_id):
        raise ValueError("invalid calibration ID")
    d=ROOT/"deploy/ansible"
    raw=(d/"lammps_lj_task_v02.in").read_bytes()
    old=json.loads((d/"lammps_lj_task_oracle_v02.json").read_bytes())
    if pin(raw)!=old["input_sha256"]:
        raise ValueError("original physical input changed")
    heat=ROOT/"temp/ambit-worker-profiles-heat-sh002/plan.json"
    source=json.loads(heat.read_bytes())
    driver=source["files"]["driver.py"]
    prop=dict(schema="ambit.trajectory-reference-input/v1",workflow="lammps-lj-pair-histogram/v1",id=reference_id,
        contract=CONTRACT,original_sha256=pin(raw),files=scripts(raw.decode()),driver=driver,
        image=next(k for k in source["scientific"]["runtime_pins"] if k.endswith(".sif")),
        runtime_pins=source["scientific"]["runtime_pins"],executable=APP)
    (ROOT/"temp"/reference_id).mkdir(mode=0o700,exist_ok=True)
    save_record(ROOT/"temp"/reference_id/"input.json",prop)


def freeze(run: str, refid: str) -> None:
    from src.ambit.trajectory_controls import CASES, SCHEMA, WORKFLOW, commands_for, task_prompt, validate_plan
    from src.ambit.noaa_oisst_workflow import source_url
    if not re.fullmatch("ambit-worker-profiles-traj-t[0-9]{3}",run):
        raise ValueError("invalid trajectory run ID")
    t=ROOT/"temp"
    ref=t/refid
    root=t/run
    calibration=json.loads((ref/"input.json").read_bytes())
    if calibration["workflow"]!=WORKFLOW or calibration["contract"]!=CONTRACT:
        raise ValueError("wrong calibration contract")
    private=(ref/"frames.dump").read_bytes()
    expected=reference(private)
    for prefix in ("","repeat-","rerun-"):
        verdict=check((ref/(prefix+"per.dat")).read_bytes(),(ref/(prefix+"mean.dat")).read_bytes(),expected)
        if not verdict["passed"]:
            raise ValueError(f"unstable or unsupported reference observable: {prefix} {verdict}")
    if not (ref/"reference.json").exists():
        save_record(ref/"reference.json",expected)
    if json.loads((ref/"reference.json").read_bytes())!=expected:
        raise ValueError("reference changed")
    receipt=json.loads((ref/"setup-receipt.json").read_bytes())
    if receipt["rc"]!=0 or not re.fullmatch(r"[1-9][0-9]*",receipt["job"]) or receipt["input_sha256"]!=pin((ref/"input.json").read_bytes()):
        raise ValueError("setup job did not complete with this calibration")
    for name,digest in receipt["outputs"].items():
        if pin((ref/name).read_bytes())!=digest:
            raise ValueError("setup artifact changed: "+name)
    state=(ref/"system.data").read_text()
    stage="obs-stage-20261121-worker-profiles-001"
    hosts={}
    for host in ["white-lion-login",*(f"white-lion-node{n}" for n in range(4,8))]:
        path=root/("preflight-"+host+".json")
        live=json.loads(path.read_bytes())
        prior=live["session"]
        last=t/("ambit-"+prior.removeprefix("obs-live-"))/("final-state-"+host+".json")
        manifest=t/(stage+"-"+host+".json")
        if (live["host"]!=host or not all(live["checks"].values()) or
            json.loads(last.read_bytes())["selected_release"]!=live["release_id"] or
            json.loads(manifest.read_bytes())["release_id"]!=live["release_id"]):
            raise ValueError("unverified deployment on "+host)
        hosts[host]=dict(release=live["release_id"],scope=live["scope"],manifest_sha256=pin(manifest.read_bytes()),
            preflight_sha256=pin(path.read_bytes()),last_session=prior,application_sha256=live["application_sha256"])
    if len({s["last_session"] for s in hosts.values()})!=1 or {s["application_sha256"] for s in hosts.values()}!={receipt["application_sha256"]}:
        raise ValueError("mixed observer session or executable")
    heat=json.loads((t/"ambit-worker-profiles-heat-sh002/plan.json").read_bytes())
    files={k:v for k,v in heat["files"].items() if k.startswith(("plugin/","contract/","src/")) and
           "heat" not in k and k not in ("contract/petsc.options","contract/worker.py")}
    d=ROOT/"deploy/ansible"
    for name in ("trajectory_science","trajectory_controls","trajectory_site","trajectory_inputs"):
        key=f"src/ambit/{name}.py"
        files[key]=(ROOT/key).read_text()
    files["driver.py"]=calibration["driver"]
    files["contract/worker.py"]=(d/"files/trajectory_rank.py").read_text()
    files.update({"contract/"+k:v for k,v in calibration["files"].items() if k!="reference.in"})
    files["public/system.data"]=state
    state_hash=pin(state.encode())
    inventory=dict(objects=[dict(name="system.data",archive=None,sha256=state_hash)],project=[],
                   stage=[dict(name="system.data",login="/stage/system.data",worker="/job-inputs/system.data")])
    plan=dict(schema=SCHEMA,workflow=WORKFLOW,run_id=run,contract=CONTRACT,stage=stage,hosts=hosts,selected_activation=prior,
        application=APP,application_sha256=receipt["application_sha256"],image=calibration["image"],
        runtime_pins=calibration["runtime_pins"],initial_sha256=state_hash,files=files,config=heat["config"],
        deadline_seconds=1800,allocation=heat["scientific"]["allocation"],probe_url=source_url(date(2023,5,1)),
        interface=heat["interface"],python=heat["python"],entry=(d/"files/trajectory_entry.py").read_text(),
        checker_sha256=pin(files["src/ambit/trajectory_science.py"].encode()),worker_sha256=pin(files["contract/worker.py"].encode()),
        reference_id=refid,reference_sha256=pin((ref/"reference.json").read_bytes()),frames_sha256=pin(private),
        counts_sha256=pin(json.dumps(expected["counts"],separators=(",",":")).encode()),reference_job=receipt["job"],
        launcher_sha256=heat["launcher_sha256"],play_sha256=pin((d/"trajectory_trial.yml").read_bytes()),
        policy_control="public task inputs mounted in every profile; no scientific project or archive dependency",
        assignments=[dict(id=run+"/"+case,case=case,profile=p,route=r,commands=commands_for(r),inventory=inventory,
                          prompt=task_prompt(p,inventory),actions=["in-run"] if r=="in-run" else ["produce","analyze"],
                          ranks_per_step=list(range(8)),step="0") for case,p,r in CASES])
    validate_plan(plan,plan["checker_sha256"])
    save_record(root/"plan.json",plan)
    print(pin((root/"plan.json").read_bytes()))


if __name__=="__main__":
    args=sys.argv[1:]
    if len(args)==2 and args[0]=="setup":
        setup(args[1])
    elif len(args)==3 and args[0]=="freeze":
        freeze(args[1],args[2])
    else:
        raise SystemExit("use setup REFERENCE or freeze RUN REFERENCE")
