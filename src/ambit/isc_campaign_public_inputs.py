"""Public scientific input declarations and Q1 evidence for recipe-free projects."""
import calendar
from collections import defaultdict
from datetime import date
import hashlib
import json
from pathlib import Path, PurePosixPath
import re

from .isc_noaa_oisst_workflow import input_name


def declarations(workflow: str, text: str, project: str) -> dict[str, dict[str, str]]:
    """Expand only the public declarations. Never enumerate the assigned project."""
    root = PurePosixPath(project)
    if not root.is_absolute() or ".." in root.parts:
        raise ValueError("Invalid recorded project root")
    local, = re.findall(r"`(inputs/[^`]*)`", text)
    if workflow == "gr4j":
        node, = re.findall(r"copy of the forcing is provided at (/\S+) on each node", text)
        return {"forcing": {str(root/local): "project", node: "node-local"}}
    if workflow == "lammps":
        return {"input-script": {str(root/local): "project"}}
    if workflow != "noaa":
        raise ValueError("Unsupported public workflow")
    first, last, month, year = re.search(r"for (\d+)[–-](\d+) (\w+) (\d{4})", text).groups()
    base, = re.findall(r"archive at (https://[^\s]+/)\.", text)
    days = [date(int(year), list(calendar.month_name).index(month), i)
            for i in range(int(first), int(last)+1)]
    return {day.isoformat(): {str(root/local/input_name(day)): "project",
                              f"{base}{day:%Y%m}/{input_name(day)}": "archive"} for day in days}


def project_declarations(root: Path, manifest: dict):
    """The operator records the original README digest and project location at provisioning."""
    files = manifest["files"]
    if "project.json" not in files and "project/README.md" not in files:
        return None
    if "project.json" not in files:
        return {}
    setup = json.loads((root/"project.json").read_bytes())
    flow = setup.get("flow")
    if flow not in {"gr4j","lammps","noaa"}:
        return {}
    path = Path(__file__).resolve().parents[2]/"review/isc27_v4/stage_campaign/option_b/projects"/flow/"README.md"
    text = path.read_bytes()
    if hashlib.sha256(text).hexdigest() != setup.get("readme"):
        return {}
    return declarations(flow, text.decode(), setup["project"])


def question_units(job: str, items: dict, operations: list, notices: list, calls: dict) -> list:
    """Answer per witnessed step and rank. A declaration alone never proves a read."""
    ranks = {(str(n["step_id"]), n["global_task_id"]) for _,n in notices
             if str(n["job_id"]) == job and n["global_task_id"] is not None}
    scoped = [r for r in operations if r["job"] == job and r["rank"] is not None]
    ranks.update((r["step"],r["rank"]) for r in scoped if r["step"] is not None)
    tasks = {(host,str(n["step_id"]),n["global_task_id"],n["task_pid"]) for host,n in notices
             if str(n["job_id"]) == job}
    images = defaultdict(list)
    for r in scoped:
        if r["operation"] == "exec" and r["birth"] is not None:
            images[r["host"],r["boot"],r["pid"],r["birth"],r["step"],r["rank"]].append(r)
    units = []
    for step,rank in sorted(ranks):
        for name,routes in items.items():
            findings = defaultdict(lambda: defaultdict(list))
            for r in scoped:
                if ((r["step"],r["rank"]) != (step,rank) or r["operation"] != "open"
                        or not r.get("success") or not r.get("read")):
                    continue
                matches = {path for path in (r["path"],r["host_path"]) if path in routes}
                if len(matches) != 1:
                    continue
                path, = matches
                findings["AMBIT"][path].append(r["evidence"])
                key = r["host"],r["boot"],r["pid"],r["birth"],step,rank
                if (r["host"],step,rank,r["pid"]) in tasks and any(img["at"] <= r["at"] for img in images[key]):
                    for view in ("V2","V4"):
                        findings[view][path].append(r["evidence"])
            native = set(findings["V4"])
            for c in calls.values():
                try:
                    value = json.loads(c.get("stdout") or "")
                except (TypeError, ValueError):
                    continue
                if not isinstance(value,dict) or (str(value.get("job")),value.get("rank")) != (job,rank):
                    continue
                if str(value.get("step")) != step and ("step" in value or sum(r == rank for _,r in ranks) != 1):
                    continue
                path = value.get("input")
                if isinstance(path,str) and path in routes:
                    for view in ("V1","V4"):
                        findings[view][path].append(dict(c["transcript"],field="return.output"))
            views = {}
            for view, paths in findings.items():
                if len(paths) == 1:
                    path, = paths
                    label = "declared" if view == "V1" or (view == "V4" and not native) else "resolved"
                    views[view] = dict(label=label,value=dict(origin=routes[path],path=path),evidence=paths[path])
            if any(findings.values()):
                units.append(dict(question="Q1",unit=[job,step,rank,name],eligible=True,views=views,truth=None))
    assigned = {u["unit"][3] for u in units}
    for name in sorted(items.keys() - assigned):
        units.append(dict(question="Q1",unit=[job,None,None,name],eligible=True,views={},truth=None,
                          reason="No witnessed rank assignment for this declared input"))
    if not units:
        units.append(dict(question="Q1",unit=[job,"unresolved_input_inventory"],eligible=True,
                          views={},truth=None,reason="Missing verified declarations or ranked job evidence"))
    return units
