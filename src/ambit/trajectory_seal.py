"""Verify the calibration, inputs and five host transports before publishing their hashes."""
import json
from pathlib import Path
import sys

from .common_agent_terminal import save_record
from .hermes_science_replay import _ordinary
from .seeded_heat_replay import read, pin
from .trajectory_controls import validate_plan
from .trajectory_science import reference


def seal(root: Path) -> None:
    plan=read(root/"plan.json")
    validate_plan(plan,pin(Path(__file__).with_name("trajectory_science.py")))
    ref=root.parent/plan["reference_id"]
    receipt=read(ref/"setup-receipt.json")
    calibration=read(ref/"input.json")
    sources=[root/"plan.json", ref/"input.json", ref/"setup-receipt.json",ref/"reference.json"]
    if (pin(ref/"input.json")!=receipt["input_sha256"] or plan["reference_sha256"]!=pin(ref/"reference.json")
        or receipt["job"]!=plan["reference_job"] or receipt["application_sha256"]!=plan["application_sha256"]
        or (ref/"reference.in").read_text()!=calibration["files"]["reference.in"]
        or pin(ref/"system.data")!=plan["initial_sha256"]
        or reference((ref/"frames.dump").read_bytes())!=read(ref/"reference.json")):
        raise ValueError("private calibration identity or bytes changed")
    for name,digest in receipt["outputs"].items():
        src=ref/name
        if pin(src)!=digest:
            raise ValueError("changed calibration artifact "+name)
        sources.append(src)
    for host in plan["hosts"]:
        path=root/"sealed-inputs"/(host+".json")
        archive=path.with_suffix(".tar.gz")
        if pin(archive)!=read(path)["archive"]["sha256"]:
            raise ValueError("native archive digest changed")
        sources.extend([archive,path,root/("final-state-"+host+".json")])
    for a in plan["assignments"]:
        name=a["case"]
        archive=root/(name+"-records.tar.gz")
        if archive.exists():
            _ordinary(root,name,allow_incomplete=True)
            sources.append(archive)
        for suffix in ("execution","ordinary"):
            receipt_path=root/(name+"-"+suffix+".json")
            if receipt_path.exists():
                sources.append(receipt_path)
    verified={str(p.relative_to(root.parent)):pin(p) for p in sources}
    for p in sources:
        p.chmod(0o400)
    path=root/"raw-inventory.json"
    manifest=dict(schema="ambit.trajectory-raw-inventory/v1",workflow=plan["workflow"],files=verified)
    if path.exists():
        if read(path)!=manifest:
            raise ValueError("source set differs from original seal")
    else:
        save_record(path,manifest)


if __name__=="__main__":
    seal(Path(sys.argv[1]))
