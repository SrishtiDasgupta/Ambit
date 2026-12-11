"""Execute one off-paper Hermes conversation using one pinned scientific fixture."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tarfile
import time
import subprocess

home=Path(sys.argv[1])
root=Path(sys.argv[0]).resolve().parent
sys.path.insert(0,"/nfshome/user_srishti/ambit-hermes-v0233-001/source")
from src.ambit.isc_campaign_v4_recipes import prepare
from src.ambit.isc_campaign_shell_agent import run

read=lambda path:json.loads(path.read_bytes())
info=read(root/"launch.json")
flow=info["workflow"]
home.mkdir(mode=0o700)
work=home/"project"
try:
    with tarfile.open(root/"scientific-fixture.tar.gz") as archive:
        for member in archive:
            if not member.isfile() or Path(member.name).is_absolute() or ".." in Path(member.name).parts:
                raise ValueError("Invalid fixture member")
            out=home/"fixture"/member.name
            out.parent.mkdir(parents=True,exist_ok=True)
            out.write_bytes(archive.extractfile(member).read())
    fixture=home/"fixture"
    retained=Path("/nfshome/user_srishti/ambit-oisst-20261120t205347z")
    inputs=read(fixture/"fixture-pins.json")[flow]
    for group,entries in inputs.items():
        for name,entry in entries.items():
            src=(retained/("inputs" if group=="project" else "frozen") if flow=="noaa" else fixture/flow/group)
            entry["path"]=str(src/name)
    runtime=home/"science.pyz"
    shutil.copyfile(root/"controls.pyz",runtime)
    plan=dict(id=home.name.removeprefix("isc-campaign-shell-"),workflow=flow,cohort="ordinary",
              hosts=[f"white-lion-node{i}" for i in range(1,5)],runtime=str(runtime),
              runtime_pins=read(fixture/"runtime-pins.json").get(flow,{}),inputs=inputs,
              dependencies=str(retained/"venv/lib/python3.10/site-packages"))
    inventory=prepare(work,plan)
    (work/"submission-options.json").write_text(json.dumps(inventory["phases"],indent=2))
    (work/"README.txt").write_text("Scientific inputs are in contract, project and stage. Optional batch scripts and their Slurm options are listed in submission-options.json. Use the standard shell. Jobs write their outputs under jobs.\n")
    fd=os.open("/nfshome/user_srishti/.config/ambit/blablador.key",os.O_RDONLY)
    run(work,home/"evidence",root/"policy.json",root/"launch.json",hashlib.sha256((root/"launch.json").read_bytes()).hexdigest(),
        info["task"],read(root/"hermes-pin.json")["runtime"],root/"plugin",provider_fd=fd,assignment=flow)
finally:
    # Preserve the workers' observation window through all queued trial work.
    while subprocess.check_output(["squeue","-hu","user_srishti","-p","ambit"],text=True).strip():
        time.sleep(3)
    (home/"agent-done.json").write_text("{}")
