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
    """Use job-scoped reads, preserving step and rank when independently placed."""
    from .isc_campaign_submission_guard import batch_origin

    scoped = [r for r in operations if r["job"] == job]
    tasks = {(host, str(n["step_id"]), n["global_task_id"], n["task_pid"])
             for host, n in notices if str(n["job_id"]) == job}
    ranks = {(step, rank) for _, step, rank, _ in tasks if rank is not None}
    ranks.update((r["step"], r["rank"]) for r in scoped if r["step"] is not None and r["rank"] is not None)
    declared_paths = {path for routes in items.values() for path in routes}
    images = defaultdict(list)
    leaves = defaultdict(list)
    groups = defaultdict(list)
    for r in scoped:
        if r["operation"] != "exec" or r["birth"] is None:
            continue
        images[r["host"], r["boot"], r["pid"], r["birth"]].append(r)
        if not r.get("cgroup") or not r.get("lineage_clean"):
            continue
        step = r["step"]
        if (r["host"], step, r["rank"], r["pid"]) in tasks and r["rank"] is not None:
            proof = [r["evidence"]]
        elif r.get("filename") == f"/var/spool/slurmd/job{job}/slurm_script":
            origin = batch_origin(r, scoped)
            if not origin["verified"]:
                continue
            step, proof = "batch", origin["evidence"]
        else:
            continue
        leaves[r["host"], r["boot"], r["cgroup"]].append((r["at"], step, r["rank"], proof))
    for r in scoped:
        if r["operation"] != "open" or not r.get("success") or not r.get("read"):
            continue
        if not declared_paths.intersection((r["path"], r["host_path"])):
            continue
        step, rank = r["step"], r["rank"]
        proof = []
        if rank is None:
            witnesses = [(step_id, task_rank, refs) for at, step_id, task_rank, refs in
                         leaves[r["host"], r["boot"], r.get("cgroup")] if at <= r["at"]]
            steps = {step_id for step_id, _, _ in witnesses}
            if len(steps) != 1:
                continue
            step, _, proof = witnesses[0]
            if step == "batch":
                origin = batch_origin(r, scoped)
                if not origin["verified"]:
                    continue
                proof = origin["evidence"]
            else:
                lineage = r.get("q1_task_lineage", {})
                matched = [refs for sid, task_rank, refs in witnesses
                           if (sid, task_rank) == (lineage.get("step"), lineage.get("rank"))]
                if not matched or not lineage.get("evidence"):
                    continue
                proof = [*lineage["evidence"], *matched[0]]
        groups[step, rank].append((r, proof))
        ranks.add((step, rank))
    units = []
    for step,rank in sorted(ranks, key=lambda pair: (pair[0] or "", -1 if pair[1] is None else pair[1])):
        for name,routes in items.items():
            findings = defaultdict(lambda: defaultdict(list))
            for r, proof in groups[step, rank]:
                matches = {path for path in (r["path"],r["host_path"]) if path in routes}
                if len(matches) != 1:
                    continue
                path, = matches
                findings["AMBIT"][path].extend([r["evidence"], *proof])
                key = r["host"],r["boot"],r["pid"],r["birth"]
                direct_task = (r["host"],step,rank,r["pid"]) in tasks
                current = max((img for img in images[key] if img["at"] <= r["at"]),
                              key=lambda img: img["at"], default=None)
                if current and (direct_task or r.get("application")):
                    for view in ("V2","V4"):
                        findings[view][path].extend([r["evidence"], current["evidence"]])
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
                          reason="No witnessed read or returned input declaration for this job"))
    if not units:
        units.append(dict(question="Q1",unit=[job,"unresolved_input_inventory"],eligible=True,
                          views={},truth=None,reason="Missing verified input declarations"))
    return units
