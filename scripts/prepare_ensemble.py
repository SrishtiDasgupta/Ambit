"""Freeze and preview the five fixed ensemble assignments."""
import base64
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.ambit.common_agent_terminal import save_record
from src.ambit.ensemble_controls import CASES, NAME, SCHEMA, WORKFLOW, EnsembleTerminal, commands_for, prompt_for
from src.ambit.ensemble_science import ABS_TOL, END, EVALUATE, LATITUDE, MEMBERS, OBJECT, REL_TOL, START, forcing
from src.ambit.ensemble_site import initialize
from src.ambit.noaa_oisst_workflow import source_url


def read(path):
    return json.loads(path.read_bytes())


def pin(path):
    return sha256(path.read_bytes()).hexdigest()


def freeze(run_id, probe_id):
    if any(not re.fullmatch(r"ambit-worker-profiles-ens-e[0-9]{3}", item) for item in (run_id, probe_id)):
        raise ValueError("invalid ensemble assignment root")
    temp = ROOT / "temp"
    fixture = temp / "ambit-ensemble-fixture-001"
    root = temp / run_id
    reference = read(fixture / "private-reference.json")
    receipt = reference["receipt"]
    raw = (fixture / NAME).read_bytes()
    converted = sha256(json.dumps(forcing(raw), separators=(",", ":")).encode()).hexdigest()
    digest = sha256(raw).hexdigest()
    if not receipt["verdict"]["passed"] or (digest, converted) != (receipt["forcing_sha256"], receipt["converted_sha256"]):
        raise ValueError("independent reference is unverified or uses different inputs")
    baseline_path = temp / "ambit-worker-profiles-traj-t001" / "plan.json"
    baseline = read(baseline_path)
    hosts = {}
    for host in ("white-lion-login", "white-lion-node4"):
        live_path = root / ("preflight-" + host + ".json")
        live = read(live_path)
        if live["host"] != host or not all(live["checks"].values()):
            raise ValueError(f"live preflight failed for {host}")
        hosts[host] = {**baseline["hosts"][host], "preflight_sha256": pin(live_path),
                       "last_session": live["session"]}
    sessions = {cfg["last_session"] for cfg in hosts.values()}
    if len(sessions) != 1:
        raise ValueError("preflight session differs across hosts")
    files = {k:v for k,v in baseline["files"].items() if k.startswith(("src/","contract/","plugin/"))
             and "trajectory" not in k and not k.endswith((".in", "worker.py"))}
    files["driver.py"] = baseline["files"]["driver.py"]
    files["contract/forcing.json"] = json.dumps(dict(forcing_sha256=digest, converted_sha256=converted))
    for name in ("ensemble_science", "ensemble_site", "ensemble_controls"):
        path = "src/ambit/" + name + ".py"
        files[path] = (ROOT / path).read_text()
    files["contract/ensemble_science.py"] = files["src/ambit/ensemble_science.py"]
    deploy = ROOT / "deploy/ansible"
    files["contract/worker.py"] = (deploy / "files/ensemble_rank.py").read_text()
    files["contract/ensemble_model.py"] = (deploy / "files/ensemble_model.py").read_text()
    assignments = []
    for case, profile, groups, operand in CASES:
        with TemporaryDirectory() as td:
            workspace = Path(td) / "preview"
            initialize(workspace, raw)
            terminal = EnsembleTerminal(workspace, profile, digest, None, time.monotonic() + 30)
            assignments.append(dict(id=run_id + "/" + case, case=case, profile=profile, groups=groups, source=operand,
                                    commands=commands_for(groups, operand), inventory=terminal.inventory, prompt=prompt_for(terminal)))
    probe = read(temp/probe_id/"archive-preflight.json")
    if probe["url"] != OBJECT or (probe["eligible"] and probe["body_sha256"] != digest):
        raise ValueError("archive operator probe does not bind this forcing")
    if probe_id != run_id:
        save_record(root/"archive-preflight.json", probe)
    plan = dict(schema=SCHEMA, workflow=WORKFLOW, run_id=run_id, files=files, hosts=hosts,
                selected_activation=sessions.pop(), stage=baseline["stage"], assignments=assignments,
                image=baseline["image"], runtime_pins=baseline["runtime_pins"], python=baseline["python"],
                config=baseline["config"], interface=baseline["interface"], deadline_seconds=1800,
                probe_url=source_url(date(2023,5,1)), forcing_url=OBJECT, forcing_sha256=digest,
                forcing_bytes=len(raw), forcing=base64.b64encode(raw).decode(), converted_sha256=converted,
                exact_archive_probe=read(root / "archive-preflight.json"), members=MEMBERS,
                reference_sha256=pin(fixture/"private-reference.json"), checker_sha256=pin(ROOT/"src/ambit/ensemble_science.py"),
                sampling=dict(start=str(START), evaluate=str(EVALUATE), end=str(END), latitude=LATITUDE,
                              tolerance_abs=ABS_TOL, tolerance_rel=REL_TOL, initial="empty stores and hydrographs"),
                allocation=dict(nodes=["white-lion-node4"], tasks=1, cpus_per_task=1, memory_mib=3072, minutes=10),
                entry=(deploy/"files/ensemble_entry.py").read_text(), play_sha256=pin(deploy/"ensemble_trial.yml"),
                launcher_sha256=baseline["launcher_sha256"])
    path = root / "plan.json"
    save_record(path, plan)
    plan_pin = pin(path)
    def preview(payload, arguments):
        return subprocess.run([sys.executable, "-B", "-c", plan["entry"], *arguments], cwd=ROOT,
                              input=payload, capture_output=True, check=False)
    accepted = preview(path.read_bytes(), [run_id, "preview", plan_pin])
    refused = preview(baseline_path.read_bytes(), [run_id, "preview", pin(baseline_path)])
    if accepted.returncode or not refused.returncode or b"invalid ensemble workload" not in refused.stderr:
        raise ValueError((accepted.stderr, refused.stderr))
    save_record(root / "preview.json", dict(plan_sha256=plan_pin, accepted=accepted.stdout.decode(),
                                            foreign_plan_refused=refused.returncode))
    print(plan_pin)


if __name__ == "__main__":
    freeze(*sys.argv[1:])
