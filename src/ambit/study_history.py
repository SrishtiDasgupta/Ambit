"""Project pinned study operations into scientific histories and figure inputs."""
from __future__ import annotations

import argparse
from collections import defaultdict
from copy import deepcopy
from functools import lru_cache
import json
from pathlib import Path
import platform

from .attributed_analysis import measure, summarize
from .attributed_journal import archive_members
from .attributed_operations import checked, digest, encode, publication, ref
from .study_population import read_pinned
from .study_provenance import pointer, pointer_value
from .study_resource_measurements import (
    BOUNDED_SCHEMA, RESOURCE_MEASURES, SCHEMA as RESOURCE_SCHEMA, resource_measurements,
)


MASKS = {
    "worker-filesystem": ({"worker", "solver"}, {"open", "seed-open", "project-open", "staged-open"}),
    "worker-network": ({"worker"}, {"proxy-connect", "send", "receive", "acquire",
                                   "forcing-proxy-connect", "forcing-proxy-receive", "forcing-proxy-receive-bytes"}),
    "login-filesystem": ({"login", "harness"}, {"open", "hash-read", "copy"}),
    "dns": (set(), set()),
    "process-exit": (set(), set()),
}
WINDOWS = {
    "jobs": "trial",
    "steps": "trial",
    "science_sockets": "application-markers",
    "science_acquisitions": "application-markers",
    "staged_opens": "application-markers",
    "solve_iterations": "independently checked solve",
    "forcing_proxy_connects": "ranked-worker-forcing-access",
    "forcing_proxy_receives": "ranked-worker-forcing-access",
    "forcing_proxy_receive_bytes": "ranked-worker-forcing-access",
    "forcing_archive_acquisitions": "ranked-worker-forcing-access",
    "forcing_archive_body_bytes": "ranked-worker-forcing-access",
}
ITERATIONS = dict(stage="workload", actors=["solver"], operation="iterations", outcomes=["reported"],
                  unit="iterations", item="item", context="context", coverage="solve_iterations")


class Evidence:
    def __init__(self, root: Path, pins: dict[str, str]):
        self.root = root.resolve()
        self.pins = pins
        self.used: dict[str, str] = {}

    @lru_cache(maxsize=48)
    def read(self, source: str) -> bytes:
        raw = read_pinned(self.root, source, self.pins[source])
        self.used[source] = self.pins[source]
        return raw

    @lru_cache(maxsize=4)
    def archive(self, source: str) -> dict[str, bytes]:
        return archive_members(self.read(source))

    def payload(self, source: str, member: str | None) -> bytes:
        return self.archive(source)[member] if member else self.read(source)

    @lru_cache(maxsize=8)
    def document(self, source: str, member: str | None):
        return json.loads(self.payload(source, member))

    def resolve(self, address: dict):
        source = address["source"]
        member = address.get("member")
        if address.get("pointer"):
            value = pointer_value(self.document(source, member), address["pointer"])
        else:
            value = self.payload(source, member)
        if address.get("embedded_pointer"):
            return pointer(value, address["embedded_pointer"])
        return deepcopy(value) if isinstance(value, (dict, list)) else value

    def record(self, address: dict):
        value = self.resolve(address)
        return json.loads(value) if isinstance(value, bytes) else value


def pick(rows: list[dict], **fields) -> list[dict]:
    return [row for row in rows if all(row.get(key) == value for key, value in fields.items())]


def actor_identity(row: dict) -> tuple[dict | None, str | None]:
    process = row.get("process") or {}
    if all(process.get(key) is not None for key in ("host", "boot_id", "pid")):
        life = next((key for key in ("start_ticks", "start_boot_ns", "exec_sequence")
                     if process.get(key) is not None), None)
        if life:
            return {key: process[key] for key in ("host", "boot_id", "pid", life)}, None
    return process or None, row["id"] if process else None


def build_history(trial: dict, rows: list[dict], calls: dict, mapping: dict, footprint: dict) -> dict:
    by_job: dict[str, list] = defaultdict(list)
    by_call: dict[str, list] = defaultdict(list)
    for row in rows:
        if row.get("job"):
            by_job[row["job"]].append(row)
        if row.get("call"):
            by_call[row["call"]].append(row)
    jobs = []
    for accepted in pick(rows, stage="scheduler", operation="accept"):
        job = accepted["job"]
        support = by_job[job]
        call = accepted.get("call") or mapping.get(job, {}).get("call")
        actors = defaultdict(list)
        for row in support:
            if row.get("process") or row.get("rank") is not None:
                process, unresolved = actor_identity(row)
                identity = (row.get("step"), row.get("rank"), process, unresolved)
                actors[encode(identity)].append(row["id"])
        steps = {row["step"]: {"step": row["step"], "rows": [row["id"]], "sources": row["sources"]}
                 for row in pick(support, stage="scheduler", operation="step")}
        for step in mapping.get(job, {}).get("steps", []):
            steps.setdefault(step["step"], step)
        jobs.append(dict(job=job, call=call, sequence=calls.get(call, {}).get("sequence"),
                         scheduler=accepted.get("scheduler_state"), accepted=accepted["id"],
                         science=trial.get("job_verdicts", {}).get(job, mapping.get(job, {}).get("science", "unknown")),
                         actors=[dict(step=v[0], rank=v[1], process=v[2],
                                      lifetime_unresolved=v[3] is not None, rows=actors[key])
                                 for key in sorted(actors) for v in [json.loads(key)]],
                         rows=[r["id"] for r in support], **{
                             key: value for key, value in mapping.get(job, {}).items()
                             if key not in {"call", "steps", "science"}
                         }, steps=list(steps.values())))
    ordered = all(job["sequence"] is not None for job in jobs)
    ordered &= len({job["sequence"] for job in jobs}) == len(jobs)
    jobs.sort(key=(lambda job: job["sequence"]) if ordered else (lambda job: job["job"]))
    transitions = [dict(**{"from": a["job"], "to": b["job"]}, from_science=a["science"],
                        to_science=b["science"]) for a, b in zip(jobs, jobs[1:])] if ordered else []
    preparation = [dict(row=row["id"], item=row["item"], call=row.get("call"),
                        component=row.get("component"), sequence=calls.get(row.get("call"), {}).get("sequence"),
                        operation=row["operation"], outcome=row["outcome"])
                   for row in rows if row["actor"] == "login" and row["operation"] in {"copy", "acquire"}]
    preparation.sort(key=lambda r: (r["sequence"] is None, r["sequence"] or 0, r["component"] or 0, r["row"]))
    uncertain = any(value.get("uncertain") and not (value.get("reconciled") or value.get("accepted"))
                    for value in calls.values())
    closed = trial["state"] == "closed" and trial["coverage"].get("jobs", {}).get("full") and not uncertain
    status = ("unstarted" if trial["state"] in {"pending", "unstarted"} else
              "unresolved" if not closed else "observed" if jobs else "no-submission")
    return dict(trial=trial["id"], block=trial["block"], profile=trial["profile"], state=trial["state"],
                status=status, controller=trial["controller"], science=trial["science"], sources=trial["sources"],
                provider=trial.get("provider"), policy=trial.get("policy_evidence"), attempts_ordered=ordered,
                unresolved_submission=uncertain or trial["state"] == "uncertain",
                unmatched_journal_rows=[r["id"] for r in rows if not r.get("call")
                                        and r["stage"] in {"proposal", "backend", "guard", "dispatch"}],
                calls=[dict(value, call=key, rows=[r["id"] for r in by_call[key]])
                       for key, value in sorted(calls.items(), key=lambda entry:
                                               (entry[1].get("sequence") is None,
                                                entry[1].get("sequence") or 0, entry[0]))],
                jobs=jobs, transitions=transitions, preparation=preparation,
                preparation_attempts=footprint.get("preparation_attempts", preparation), footprint=footprint)


def route_signature(history: dict, axes: list[str], *, job_order: str = "require") -> dict:
    """The explicitly selected projection excludes physical identities."""
    status = history["status"]
    jobs = history["jobs"]
    keys = {"selection": "selected", "use": "use", "outcome": "science"}
    if job_order == "ignore":
        jobs = sorted(jobs, key=lambda job: encode([job.get(keys[k]) for k in axes if k in keys]))
    signature = {}
    if "selection" in axes:
        values = [job.get("selected") for job in jobs]
        if (any(value is None for value in values) or
                (len(jobs) > 1 and job_order == "require" and not history.get("attempts_ordered"))):
            status = "unresolved"
        signature["selection"] = values
    if "preparation" in axes:
        signature["preparation"] = sorted([str(row["item"]), row["operation"], row["outcome"]]
                                          for row in history["preparation"])
    if "use" in axes:
        uses = [job.get("use") for job in jobs]
        if any(value is None for value in uses):
            status = "unresolved"
        signature["use"] = uses
    if "outcome" in axes:
        signature["outcome"] = [job["science"] for job in jobs]
    return dict(status=status, projection=signature,
                id=digest(encode([status, signature])) if status == "observed" else status)


def mask_rows(rows: list[dict], masks: set[str]) -> tuple[list[dict], list[dict]]:
    removed = set()
    for name in masks:
        actors, operations = MASKS[name]
        removed.update(row["id"] for row in rows
                       if row["actor"] in actors and row["operation"] in operations)
    while True:
        dependents = {row["id"] for row in rows if removed.intersection(row["parents"])}
        if dependents <= removed:
            break
        removed.update(dependents)
    return ([row for row in rows if row["id"] not in removed], [row for row in rows if row["id"] in removed])


def measure_history(rows: list, trial: dict, specs: dict, removed: list, masks: set[str]) -> dict:
    values = {}
    for name, specification in specs.items():
        value = measure(rows, trial, specification, name=name)
        if masks:
            masked = any(set(specification["actors"]) & MASKS[channel][0]
                         and (specification["operation"] in MASKS[channel][1]
                              or specification["operation"] == "*") for channel in masks)
            masked |= bool(removed and measure(removed, trial, specification)["row_ids"])
            if masked:
                value.update(total=None, coverage=dict(value["coverage"], full=False, covered=[],
                                                       unavailable=value["coverage"]["expected"],
                                                       reason="required source withheld"), exclusive=None, neither=None)
                if "decomposition_complete" in value:
                    value["decomposition_complete"] = False
        values[name] = dict(value, definition=specification, denominator=1,
                            window=WINDOWS.get(specification["coverage"], "published measurement coverage"))
    return values


def heat_iterations(trial: dict, rows: list[dict], history: dict) -> tuple[dict, list[dict]]:
    accepted = {row["id"]: row for row in pick(rows, stage="scheduler", operation="accept")}
    observations = []
    expected = [job["job"] for job in history["jobs"]]
    covered = []
    for job in history["jobs"]:
        if type(job.get("iterations")) is int and job["iterations"] >= 0:
            grid = ((job.get("selected") or {}).get("solve") or {}).get("grid")
            observations.append(dict(accepted[job["accepted"]], stage="workload", actor="solver",
                                     operation="iterations", outcome="reported", unit="iterations",
                                     value=job["iterations"], item=grid, context=job["job"]))
            covered.append(job["job"])
    full = history["status"] in {"observed", "no-submission"} and len(covered) == len(expected)
    expected = expected or ["trial"]
    covered = covered or (["trial"] if full else [])
    sources = [source for job in history["jobs"] for source in job.get("sources", [])]
    coverage = dict(trial["coverage"], solve_iterations=dict(expected=expected, covered=covered, full=full,
                    unavailable=sorted(set(expected) - set(covered)), sources=sources or trial["sources"],
                    reason=None if full else "solve outcome or iteration witness unavailable"))
    return dict(trial, coverage=coverage), rows + observations


def addresses(trial: dict, rows: list, history: dict, values: dict) -> list[dict]:
    refs = list(trial["sources"])
    refs.extend(ref for row in rows for ref in row["sources"])
    refs.extend(ref for call in history["calls"] for ref in call.get("sources", []))
    refs.extend(ref for job in history["jobs"] for ref in job.get("sources", []))
    refs.extend(ref for job in history["jobs"] for step in job["steps"] for ref in step["sources"])
    refs.extend(ref for value in values.values() for ref in value["coverage"]["sources"])
    refs.extend(history["footprint"].get("sources", []))
    return [json.loads(raw) for raw in sorted({encode(ref) for ref in refs})]


def resource_caption(footprint: dict) -> dict:
    return {name: {key: value for key, value in resource.items() if key not in {"observations", "counts", "rank_connection_bounds"}}
            | ({"counts": {k: v for k, v in resource["counts"].items()
                           if k not in {"members", "unresolved_objects"}}} if "counts" in resource else {})
            for name, resource in footprint["resources"].items()}


def history_contrasts(trials: dict, values: dict, specs: dict) -> list[dict]:
    contrasts = summarize(trials, values, {**specs, **RESOURCE_MEASURES})
    for contrast in contrasts:
        name = contrast["measurement"]
        if name not in RESOURCE_MEASURES:
            continue
        schema = BOUNDED_SCHEMA if any("bounds" in t[name] for t in values.values()) else RESOURCE_SCHEMA
        contrast["definition"] = dict(RESOURCE_MEASURES[name], schema=schema,
                                      unit="occurrence", denominator="assigned trial")
        contrast["contributions"] = [
            dict(slot=slot, profile=profile, **{
                key: values[slot][name][key] for key in
                ("subtotal", "total", "coverage", "window", "observation", "row_ids", "bounds")
                if key in values[slot][name]
            })
            for profile, summary in contrast["profiles"].items() for slot in summary["assignments"]
        ]
    return contrasts


def publish(table: Path, evidence: Path, destination: Path, spec: Path, definition: dict, *,
            supplement: dict[str, str] | None = None, masks: set[str] | None = None,
            population: dict | None = None, proxy_bounds: bool = False) -> dict:
    from .study_history_mapping import map_trial

    checked(definition, "ambit.study-route-definitions/v1")
    intermediate = (table / "manifest.json").read_bytes()
    manifest = checked(json.loads(intermediate), "ambit.attributed-operations/v1")
    if (table / "manifest.sha256").read_text().strip() != digest(intermediate):
        raise ValueError("history operation-table manifest digest differs")
    raw = (table / "operations.jsonl").read_bytes()
    spec_bytes = spec.read_bytes()
    if digest(raw) != manifest["operations_sha256"] or digest(spec_bytes) != manifest["measurement_sha256"]:
        raise ValueError("history operation table or measurement specification differs")
    specs = checked(json.loads(spec_bytes), "ambit.operation-measurements/v1")["measures"]
    pins = dict(supplement or {})
    for name, pin in manifest["sources"].items():
        if name in pins and pins[name] != pin:
            raise ValueError(f"conflicting history evidence pin: {name}")
        pins[name] = pin
    inputs = Evidence(evidence, pins)
    masks = masks or set()
    if masks - MASKS.keys():
        raise ValueError("unsupported history source mask")
    grouped = defaultdict(list)
    seen = set()
    for line in raw.splitlines():
        row = json.loads(line)
        if (row["trial"] not in manifest["trials"] or row["id"] in seen
                or row["id"] != digest(encode([row["trial"], row["identity"]]))):
            raise ValueError("invalid history occurrence identity")
        seen.add(row["id"])
        grouped[row["trial"]].append(row)
    histories, cells, aligned, values, frequencies = {}, [], [], {}, {}
    if {trial["workload"] for trial in manifest["trials"].values()} == {"heat"}:
        specs = dict(specs, solve_iterations=ITERATIONS)
    expected = ([s["id"] for b in population["blocks"] for s in b["slots"]]
                if population else list(manifest["trials"]))
    if set(expected) != manifest["trials"].keys():
        raise ValueError("history differs from assigned population")
    for key in expected:
        trial = manifest["trials"][key]
        config = definition["workflows"][trial["workload"]]
        axes = config["axes"]
        if not axes or len(axes) != len(set(axes)) or set(axes) - {"selection", "preparation", "use", "outcome"}:
            raise ValueError("invalid route-projection axes")
        job_order = config.get("job_order", "require")
        if job_order not in {"require", "ignore"}:
            raise ValueError("invalid route job order")
        rows, removed = mask_rows(grouped[key], masks)
        calls, mapping, footprint = map_trial(trial, rows, inputs, masks, proxy_bounds=proxy_bounds)
        history = build_history(trial, rows, calls, mapping, footprint)
        scope, observations = heat_iterations(trial, rows, history) if "solve_iterations" in specs else (trial, rows)
        values[key] = measure_history(observations, scope, specs, removed, masks)
        native_values = resource_measurements(trial, footprint)
        values[key].update(native_values)
        history["resource_measurements"] = native_values
        route = route_signature(history, axes, job_order=job_order)
        if ("preparation" in axes and route["status"] == "observed" and "login-filesystem" in masks):
            route.update(status="unresolved", id="unresolved", reason="preparation source withheld")
        histories[key] = history
        refs = addresses(trial, rows, history, values[key])
        resources = resource_caption(footprint)
        cell = dict(slot=key, block=trial["block"], profile=trial["profile"], controller=trial["controller"],
                    science=trial["science"], state=trial["state"], policy=trial.get("policy_status"),
                    route=route, denominator=1, jobs=[job["job"] for job in history["jobs"]],
                    rows=[row["id"] for row in rows], sources=refs, measurements=values[key],
                    trial_resource_coverage=resources)
        cells.append(cell)
        stratum = tuple(trial.get(k) for k in ("campaign", "controller", "interface", "start", "group", "profile"))
        group = frequencies.setdefault(stratum, defaultdict(list))
        group[route["id"]].append(key)
        item = config["aligned_item"]
        selected_jobs = []
        for job in history["jobs"]:
            selected = dict(job=job["job"], selection=(job.get("selected") or {}).get(item),
                            observed=(job.get("items") or {}).get(item, []), sources=job.get("sources", []))
            if item == "trajectory" and "open_attempts" in job:
                selected["open_attempts"] = job["open_attempts"]
            selected_jobs.append(selected)
        aligned.append(dict(slot=key, block=trial["block"], profile=trial["profile"], item=item,
                            state=history["status"], assignment_state=trial["state"],
                            science=trial["science"], denominator=1,
                            preparation=[r for r in history["preparation"] if r["item"] == item],
                            preparation_attempts=[r for r in history["preparation_attempts"] if r["item"] == item],
                            jobs=selected_jobs, sources=refs, rows=cell["rows"],
                            trial_resource_coverage=resources,
                            coverage={name: value["coverage"] for name, value in values[key].items()}))
    references = {encode(address) for cell in cells for address in cell["sources"]}
    for address in sorted(references):
        inputs.resolve(json.loads(address))
    metadata = dict(route_definition_sha256=digest(encode(definition)), table_sha256=digest(intermediate),
                    measurement_sha256=digest(spec_bytes), source_masks=sorted(masks),
                    resource_measurement_schema=BOUNDED_SCHEMA if proxy_bounds else RESOURCE_SCHEMA,
                    campaign_manifest_sha256=(population or {}).get("campaign_manifest_sha256"),
                    interpretation=definition["interpretation"])
    with publication(destination) as output:
        (output / "route-definition.json").write_bytes(encode(definition))
        products = {
            "history.json": dict(schema="ambit.study-history/v1", **metadata, trials=histories),
            "route-figure.json": dict(schema="ambit.study-route-figure/v1", **metadata, cells=cells,
                                      frequencies=[dict(stratum=list(stratum),
                                                        assigned=sum(map(len, groups.values())),
                                                        routes={route: dict(count=len(slots), slots=slots)
                                                                for route, slots in groups.items()})
                                                   for stratum, groups in frequencies.items()]),
            "aligned-figure.json": dict(schema="ambit.study-aligned-figure/v1", **metadata, cells=aligned),
            "contrasts.json": dict(schema="ambit.study-history-contrasts/v1", **metadata,
                                   contrasts=history_contrasts(manifest["trials"], values, specs)),
        }
        for name, value in products.items():
            (output / name).write_bytes(encode(value))
        readers = ["study_history.py", "study_history_mapping.py", "study_history_noaa.py",
                   "study_resource_measurements.py"]
        if proxy_bounds:
            readers.extend(["study_proxy_transfer.py", "noaa_oisst_worker_profile_replay.py",
                            "attributed_analysis.py"])
        report = dict(cells=len(cells) + len(aligned), references=len(references), unresolved=[],
                      python=platform.python_version(),
                      sources=inputs.used, products={name: digest(encode(value)) for name, value in products.items()},
                      readers={name: digest(Path(__file__).with_name(name).read_bytes()) for name in readers})
        (output / "evidence-audit.json").write_bytes(encode(report))
    inputs.read.cache_clear()
    inputs.archive.cache_clear()
    return report


def load_definition(path: Path, sha256: str) -> dict:
    data = path.read_bytes()
    if digest(data) != sha256:
        raise ValueError("route definition digest differs")
    return checked(json.loads(data), "ambit.study-route-definitions/v1")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("table", type=Path)
    parser.add_argument("--table-sha256", required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--route-definition", type=Path, required=True)
    parser.add_argument("--route-definition-sha256", required=True)
    parser.add_argument("--supplement", action="append", default=[])
    parser.add_argument("--proxy-transfer-revision", choices=("v1", "v2"), default="v1")
    parser.add_argument("--withhold", action="append", choices=sorted(MASKS), default=[])
    args = parser.parse_args()
    if digest((args.table / "manifest.json").read_bytes()) != args.table_sha256:
        raise ValueError("fixed control table manifest digest differs")
    definition = load_definition(args.route_definition, args.route_definition_sha256)
    publish(args.table, args.evidence, args.output, args.spec, definition,
            supplement=dict(value.rsplit("=", 1) for value in args.supplement), masks=set(args.withhold),
            proxy_bounds=args.proxy_transfer_revision == "v2")
