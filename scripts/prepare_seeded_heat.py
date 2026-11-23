"""Freeze the five prospective seeded heat controls and their live preflight."""
from __future__ import annotations

from datetime import date
import base64
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import tarfile
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.ambit.common_agent_terminal import save_record
from src.ambit.hermes_heat_revision import fixed_heat_commands, heat_prompt
from src.ambit.seeded_heat_controls import CASES
from src.ambit.noaa_oisst_workflow import source_url
from src.ambit.heat_qualification import CONTRACT


def digest(p: Path) -> str:
    return sha256(p.read_bytes()).hexdigest()


def freeze(run: str) -> Path:
    if not re.fullmatch("ambit-worker-profiles-heat-sh[0-9]{3}",run):
        raise ValueError("invalid seeded heat assignment")
    t=ROOT/"temp"
    root=t/run
    old=t/"ambit-worker-profiles-heat-002"
    noaa=t/"ambit-worker-profiles-noaa-rf006"
    oldplan=json.loads((old/"plan.json").read_bytes())
    historical=json.loads((noaa/"bundle.json").read_bytes())
    stage="obs-stage-20261121-worker-profiles-001"
    hosts={}
    for h in ["white-lion-login",*oldplan["allocation"]["nodes"]]:
        ref=root/("preflight-"+h+".json")
        live=json.loads(ref.read_bytes())
        manifest=t/(stage+"-"+h+".json")
        prior=live["session"]
        prior_run="ambit-"+prior.removeprefix("obs-live-")
        restored=t/prior_run/("final-state-"+h+".json")
        previous=t/(prior+"-"+h+".json")
        if (live["host"]!=h or not live["checks"] or not all(live["checks"].values()) or
            live["release_id"]!=json.loads(previous.read_bytes())["release_id"] or
            live["release_id"]!=json.loads(restored.read_bytes())["selected_release"] or
            live["release_id"]!=json.loads(manifest.read_bytes())["release_id"]):
            raise ValueError("unverified previous or target release on "+h)
        hosts[h]=dict(release=live["release_id"],scope=live["scope"],manifest_sha256=digest(manifest),
                      preflight_sha256=digest(ref),restoration_sha256=digest(restored),
                      selected_activation_sha256=digest(previous),last_session=live["session"])
    scientific={k:oldplan[k] for k in ["numerical_contract","seed","allocation","runtime_pins","binary_sha256","openblas_sha256"]}
    seed=scientific["seed"]
    if scientific["numerical_contract"]!=CONTRACT or seed["job_id"]!="14834" or seed["sha256"]!="fdbbaf6c85cf2c1bdf4a6a1a5b49249b6807c9917c3c1d39c202c9828ab6c4ce" or seed["bytes"]!=33808:
        raise ValueError("historical seed or contract changed")
    history=json.loads(json.loads((old/"fixed-execution.json").read_bytes())["stdout"])
    archive=old/"scientific-artifacts.tar.gz"
    member="a-direct/project/seed.petsc"
    if digest(archive)!=history["archive"]["sha256"] or history["archive"]["files"][member]!=seed["sha256"]:
        raise ValueError("historical seed archive custody failed")
    with tarfile.open(archive) as tar:
        payload=tar.extractfile(member).read()
    if sha256(payload).hexdigest()!=seed["sha256"] or len(payload)!=seed["bytes"]:
        raise ValueError("historical project fixture changed")
    if len({v["last_session"] for v in hosts.values()})!=1:
        raise ValueError("predecessor differs between hosts")
    files={k:v for k,v in historical["files"].items() if k not in ["backend.py","contract/worker.py"]}
    for p in ["src/ambit/hermes_heat_revision.py","src/ambit/seeded_heat_controls.py","src/ambit/heat_qualification.py"]:
        files[p]=(ROOT/p).read_text()
    files.update({"src/__init__.py":"","src/ambit/__init__.py":"",
        "contract/worker.py":(ROOT/"deploy/ansible/files/common_heat_rank_v03.py").read_text()})
    for f,target in [("driver.py","driver.py"),("petsc.options","contract/petsc.options")]:
        if digest(old/f)!=oldplan["source_pins"][f]:
            raise ValueError("historical input changed: "+f)
        files[target]=(old/f).read_text()
    if digest(ROOT/"src/ambit/heat_qualification.py")!=oldplan["source_pins"]["checker.py"]:
        raise ValueError("checker changed")
    with tarfile.open(noaa/"login-fetch-records.tar.gz") as tar:
        config=json.load(tar.extractfile("journal/backend.json"))["config"]
    inventory=dict(objects=[dict(name="seed.petsc",sha256=seed["sha256"],archive=None)],
                   project=[dict(name="seed.petsc",login="/project/seed.petsc",worker="/shared-project/seed.petsc")],stage=[])
    assignments=[]
    for case,profile,route in CASES:
        assignments.append(dict(id=run+"/"+case,case=case,profile=profile,route=route,inventory=inventory,
            prompt=heat_prompt(SimpleNamespace(profile=profile,inventory=inventory)),commands=fixed_heat_commands(route,inventory)))
    ansible=ROOT/"deploy/ansible"
    plan=dict(schema="ambit.seeded-heat-fixed/v1",run_id=run,assignments=assignments,stage=stage,hosts=hosts,
        selected_activation=prior,historical_plan_sha256=digest(old/"plan.json"),
        setup_version=2,fixture=dict(archive_sha256=digest(archive),member=member,payload=base64.b64encode(payload).decode()),
        deadline_seconds=1800,scientific=scientific,config=config,files=files,
        entry=(ansible/"files/seeded_heat_entry.py").read_text(),
        interface={k:historical["fixed_interface"][k] for k in ["runtime","tools"]},
        launcher_sha256=digest(ansible/"noaa_oisst_worker_profiles_fixed_v01.yml"),
        play_sha256=digest(ansible/"seeded_heat_trial.yml"),
        python="/nfshome/user_srishti/ambit-hermes-v0233-001/source/.venv/bin/python",
        probe_url=source_url(date(2023,5,1)),build="/nfshome/user_srishti/ambit-heat-v01-link/output",
        expectation=dict(ranks=list(range(8)),cold_opens_per_rank=0,warm_min_opens_per_rank=1,
                         staged_copy_bytes=33808,other_copy_bytes=0,provider_requests=0))
    save_record(root/"plan.json",plan)
    return root/"plan.json"


if __name__=="__main__":
    print(digest(freeze(sys.argv[1])))
