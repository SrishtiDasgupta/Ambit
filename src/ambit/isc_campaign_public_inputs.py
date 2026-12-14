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


class PublicInputs(dict):
    """README routes with optional independently pinned object attestations."""

    def __init__(self, routes, objects):
        super().__init__(routes)
        self.objects = objects


def _sealed_json(root: Path, manifest: dict, name: str) -> dict:
    if name not in manifest["files"]:
        return {}
    raw = (root / name).read_bytes()
    if hashlib.sha256(raw).hexdigest() != manifest["files"][name].get("sha256"):
        raise ValueError(f"Unverified Q1 input: {name}")
    return json.loads(raw)


def _attestations(root: Path, manifest: dict, routes: dict) -> dict:
    if "input-objects.json" not in manifest["files"]:
        return {}
    setup = _sealed_json(root, manifest, "project.json")
    inventory = _sealed_json(root, manifest, "input-objects.json")
    pins = _sealed_json(root, manifest, "trial.json").get("input_hashes", {})
    forcing = _sealed_json(root, manifest, "site.json").get("forcing")
    allowed = {path: origin for paths in routes.values() for path, origin in paths.items()}
    objects = defaultdict(list)
    for row in inventory["objects"]:
        path, host = row["path"], row["host"]
        origin = allowed.get(path)
        if not origin or not host or not row.get("boot"):
            continue
        expected = pins.get(host, {}).get(path)
        refs = [{"file":"trial.json", "field":"input_hashes", "host":host, "path":path}] if expected else []
        if origin == "project":
            filename = PurePosixPath(path).name
            fixture = setup.get("inputs", {}).get(filename)
            if fixture and expected and fixture != expected:
                continue
            if fixture:
                refs.append({"file":"project.json", "field":"inputs", "key":filename})
            expected = fixture or expected
        elif origin == "node-local" and forcing is not None:
            node = re.fullmatch(r"white-lion-node([1-4])", host)
            if not node or not isinstance(forcing, list) or len(forcing) != 4:
                continue
            index = int(node[1]) - 1
            if expected and expected != forcing[index]:
                continue
            expected = forcing[index]
            refs.append({"file":"site.json", "field":"forcing", "index":index})
        if not re.fullmatch(r"[a-f0-9]{64}", row.get("sha256", "")) or expected != row["sha256"]:
            continue
        fields = ("device_major", "device_minor", "inode", "mount_id")
        if (any(type(row.get(k)) is not int or row[k] < 0 for k in fields)
                or not row["inode"] or not row["mount_id"] or not row.get("filesystem")
                or row.get("storage_class") not in {"shared", "node-local", "unknown"}):
            continue
        key = host, row["boot"], row["device_major"], row["device_minor"], row["inode"]
        objects[key].append(dict(row, pin_evidence=refs))
    return objects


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
    if setup.get("population") == "multi-step":
        # The operator seals the pre-trial README and the input declaration table.
        path = root / "declarations/README.md"
        text = path.read_bytes()
        if hashlib.sha256(text).hexdigest() != setup.get("readme"):
            raise ValueError("Multi-step public declaration differs from the fixture")
        base = PurePosixPath(setup["project"]) / "inputs"
        if flow == "lammps" and b"`inputs/system.in`" in text:
            routes = {"initial-system": {str(base / "system.in"): "project"}}
        elif flow == "gr4j" and b"`inputs/catchments.csv`" in text:
            import csv
            raw = (root / "declarations/catchments.csv").read_bytes()
            if hashlib.sha256(raw).hexdigest() != setup["inputs"]["catchments.csv"]:
                raise ValueError("Catchment declaration table differs from the fixture")
            names = [row["catchment"] for row in csv.DictReader(raw.decode().splitlines())]
            if len(set(names)) != 4 or any(not re.fullmatch("[a-z]+", name) for name in names):
                raise ValueError("Invalid catchment declaration")
            routes = {name: {str(base / (name + ".csv")): "project"} for name in names}
            routes["catchment-table"] = {str(base / "catchments.csv"): "project"}
        else:
            raise ValueError("Unrecognised multi-step README")
    else:
        text = path.read_bytes()
        if hashlib.sha256(text).hexdigest() != setup.get("readme"):
            return {}
        routes = declarations(flow, text.decode(), setup["project"])
    inputs = PublicInputs(routes, _attestations(root, manifest, routes))
    host_pins = _sealed_json(root, manifest, "trial.json").get("input_hashes", {})
    forcing = _sealed_json(root, manifest, "site.json").get("forcing", [])
    inputs.path_pins = {}
    for alternatives in routes.values():
        for path, origin in alternatives.items():
            if origin == "project":
                key = PurePosixPath(path).name
                digest = setup.get("inputs", {}).get(key)
                if digest and re.fullmatch(r"[a-f0-9]{64}", digest):
                    inputs.path_pins[None,path] = digest, dict(file="project.json",field="inputs",key=key)
            elif origin == "node-local" and isinstance(forcing,list) and len(forcing)==4:
                for index, digest in enumerate(forcing):
                    if isinstance(digest,str) and re.fullmatch(r"[a-f0-9]{64}", digest):
                        inputs.path_pins[f"white-lion-node{index+1}",path] = digest, dict(
                            file="site.json",field="forcing",index=index)
            for host, pins in host_pins.items():
                if path in pins:
                    known = inputs.path_pins.get((host,path), inputs.path_pins.get((None,path)))
                    digest = pins[path]
                    inputs.path_pins[host,path] = ((digest,dict(file="trial.json",field="input_hashes",
                        host=host,path=path)) if isinstance(digest,str) and re.fullmatch(r"[a-f0-9]{64}",digest)
                        and (not known or known[0]==digest) else None)
    return inputs


def _opened_object(row: dict, routes: dict, inventory: dict) -> tuple[dict, list]:
    kernel_path = row.get("resolved_host_path") or row.get("kernel_path")
    obj = row.get("object_id")
    identified = (isinstance(obj, (tuple, list)) and len(obj) == 5
                  and all(type(n) is int and n >= 0 for n in obj)
                  and obj[0] and obj[1] and obj[-1])
    matches = inventory.get((row["host"], row["boot"], *obj[-3:]), []) if identified else []
    matches = [m for m in matches if m["path"] in routes]
    facts = {(m["storage_class"], m["filesystem"], m["sha256"]) for m in matches}
    obj_paths = sorted({m["path"] for m in matches})
    verified = len(facts) == 1
    storage = next(iter(facts))[0] if verified else "unknown"
    origins = {routes[p] for p in obj_paths}
    observed_path = kernel_path or row.get("requested_path")
    answer = dict(host=row["host"], boot=row["boot"], path=kernel_path,
                  requested_path=row.get("requested_path"), object_id=list(obj) if identified else None,
                  storage_class=storage, origin=next(iter(origins)) if verified and len(origins)==1 else "unknown",
                  declared_paths=obj_paths if verified else [], alias=bool(observed_path and obj_paths
                      and observed_path not in obj_paths) if verified else None)
    if verified:
        answer.update(filesystem=matches[0]["filesystem"], sha256=matches[0]["sha256"])
    return answer, matches if verified else []


def question_units(job: str, items: dict, operations: list, notices: list, calls: dict, *, all_processes=False, coverage=None) -> list:
    """One public Q1 unit per job and declared input, independent of rank and E1."""
    from .isc_campaign_worker_tree import live_image

    scoped = [row for row in operations if row["job"] == job and row.get("tree")]
    unplaced_reads = [row for row in operations if all_processes and row["job"] == job
                      and not row.get("tree") and row["operation"] == "open"
                      and row.get("success") and row.get("read")]
    tasks = {(host, str(n["step_id"]), n["global_task_id"], n["task_pid"])
             for host, n in notices if str(n["job_id"]) == job}
    images = defaultdict(list)
    for row in scoped:
        if row["operation"] == "exec":
            images[row["host"], row["boot"], row["pid"]].append(row)
    reads = [r for r in scoped if r["operation"] == "open" and r.get("success") and r.get("read")]
    units = []
    for name, routes in items.items():
        answers, objects, object_refs = {}, {}, []
        native_paths, returned_paths = defaultdict(list), defaultdict(list)
        path_versions = {}
        pins = getattr(items, "path_pins", {})
        for row in reads:
            path_names = {row.get(k) for k in ("path", "host_path", "kernel_path", "resolved_host_path")}
            obj, matches = _opened_object(row, routes, getattr(items, "objects", {}))
            if not path_names.intersection(routes) and not matches:
                continue
            # Distinct spellings and inode replacements both survive aggregation. An
            # unenriched open cannot establish equality with another unenriched open.
            key = json.dumps(obj, sort_keys=True)
            if obj["object_id"] is None:
                key += json.dumps(row["evidence"], sort_keys=True)
            objects[key] = obj
            tree = row["tree"]
            object_refs.extend([row["evidence"], *tree["evidence"]])
            for match in matches:
                object_refs.append(dict(file="input-objects.json", host=match["host"],
                                        path=match["path"], sha256=match["sha256"]))
                object_refs.extend(match["pin_evidence"])
            identity = row["host"], row["boot"], row["pid"]
            latest = live_image(images[identity], row["birth"], row["at"])
            direct = (row["host"], tree["step"], tree.get("rank"), row["pid"]) in tasks
            if all_processes or (latest and (direct or row.get("application"))):
                for path in routes.keys() & {row.get("path"), row.get("host_path")}:
                    native_paths[path].append(row["evidence"])
                    host = row["host"]
                    pin = pins.get((host,path), pins.get((None,path)))
                    if pin and not row.get("path_truncated"):
                        path_versions[host,path] = pin
                    if latest:
                        native_paths[path].append(latest["evidence"])
        reported_versions = []
        for call in calls.values():
            try:
                payload = json.loads(call.get("stdout") or "")
            except (TypeError, ValueError):
                continue
            if isinstance(payload, dict) and str(payload.get("job")) == job:
                path = payload.get("input")
                if isinstance(path, str) and path in routes:
                    returned_paths[path].append(dict(call["transcript"], field="return.output"))
                    digest = payload.get("input_sha256")
                    if isinstance(digest, str) and re.fullmatch(r"[a-fA-F0-9]{64}", digest):
                        reported_versions.append(dict(path=path, sha256=digest.lower(),
                                                      host=payload.get("host") if isinstance(payload.get("host"), str) else None))
        if objects:
            answers["AMBIT"] = dict(label="resolved", value={"objects": [objects[k] for k in sorted(objects)]},
                                    evidence=object_refs)
        combined = {p: native_paths.get(p, []) + returned_paths.get(p, [])
                    for p in native_paths.keys() | returned_paths.keys()}
        for view, paths, label in (("V1", returned_paths, "declared"), ("V2", native_paths, "resolved"),
                                   ("V4", combined, "declared" if returned_paths.keys() - native_paths.keys()
                                    else "resolved")):
            if paths:
                answers[view] = dict(label=label, value={"paths": sorted(paths)},
                                     evidence=[ref for path in sorted(paths) for ref in paths[path]])
                if view == "V4" and path_versions:
                    answers[view]["value"]["fixture_path_versions"] = [
                        dict(host=h,path=p,sha256=pin[0]) for (h,p),pin in sorted(path_versions.items())]
                    answers[view]["evidence"].extend(pin[1] for pin in path_versions.values())
                if view in ("V1","V4") and reported_versions:
                    answers[view]["value"]["reported_input_versions"] = reported_versions
        # An output-only or otherwise ambiguous open blocks a negative answer too.
        # Coverage is supplied only by views with an audited whole-job observation.
        if coverage and not objects:
            all_opens = [r for r in scoped if r["operation"] == "open" and r.get("success")]
            aliases = getattr(items, "objects", {})
            pinned_paths = {(m["host"], m["boot"], m["path"]) for bundle in aliases.values() for m in bundle}
            uncertain = False
            for row in all_opens:
                obj, matches = _opened_object(row, routes, aliases)
                if (matches or not obj["object_id"] or not obj["path"] or row.get("path_truncated")
                        or any(row.get(k) in routes for k in ("path","host_path","kernel_path","resolved_host_path"))
                        or not all((row["host"], row["boot"], p) in pinned_paths for p in routes if p.startswith("/"))):
                    uncertain = True
                    break
            if not uncertain:
                for view, refs in coverage.items():
                    if refs and view not in answers:
                        answers[view] = dict(label="resolved", value={"status":"not opened"}, evidence=refs)
        unknown_refs = defaultdict(list)
        for row in unplaced_reads:
            paths = {row.get(k) for k in ("path", "host_path", "kernel_path", "resolved_host_path")}
            _, matches = _opened_object(row, routes, getattr(items, "objects", {}))
            if matches or paths.intersection(routes) or row.get("path_truncated") or not any(paths):
                unknown_refs["AMBIT"].append(row["evidence"])
            if routes.keys() & {row.get("path"), row.get("host_path")}:
                for view in ("V2", "V4"):
                    unknown_refs[view].append(row["evidence"])
        for view, refs in unknown_refs.items():
            previous = answers.get(view, {})
            partial = dict(previous.get("value", {}))
            partial.pop("status", None)
            partial.setdefault("objects" if view == "AMBIT" else "paths", [])
            answers[view] = dict(label="unknown", value=dict(partial, completeness="unknown"),
                                 evidence=previous.get("evidence", []) + refs,
                                 reason="Input open has unverified job membership")
        units.append(dict(question="Q1", unit=[job, name], eligible=True, views=answers, truth=None))
    if not units:
        units.append(dict(question="Q1", unit=[job, "unresolved_input_inventory"], eligible=True,
                          views={}, truth=None, reason="Missing verified input declarations"))
    return units
