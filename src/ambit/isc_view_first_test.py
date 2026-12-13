"""Offline five-case comparison under the frozen ISC view contract, revision 2."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from ipaddress import ip_address
import json
from pathlib import Path, PurePosixPath
import re
import shlex
from typing import Any

from .study_history import Evidence
from .study_history_noaa import (
    capture, file_records, life_sources, worker_windows,
)
from .study_operator_questions import socket_answer
from .study_site_policy import accepted
from .network_socket_record_decoder import socket_record_bytes
from .storage.jsonl_network_sensor_records import decode_network_sensor_record
from .worker_profile_replay import (
    _ancestors, _native_notices, _rank_process_intervals, _socket_records_for_pids,
)
from .schemas.process_sensor_records import ExitEvent, ForkEvent

Record = dict[str, Any]
SCHEMA = "ambit.isc-view-questions/v2-first-test"
CONTRACT = Path("docs/ambit/isc_view_questions_v2.json")
PROMPT = Path("docs/ambit/CODEX_PROMPT_V4_FIRST_TEST.md")
RELEASE = Path("temp/isc-propagation-corrected-release/manifest.json")
RELEASE_PIN = "700082d67b86021f452fc86f9b7dda16fd988287181fd16c3ced10bdc877006a"
VIEWS = ("V1", "V2", "V3", "V4", "AMBIT")
VIEW_FIELDS = {
    "V1": {
        "provider": "request response",
        "call": "id command result exit_code host dispatch returned executor_pid",
        "accounting": "job step state exit_code tasks nodes text",
        "telemetry": "host job measurements",
    },
    "V2": {
        "job": "job batch launch binds stdout stderr",
        "slurm_extern_step": "job step state exit_code nodes start end elapsed_seconds included_in_workload_timing",
        "rank": "job step rank host pid",
        "worker_exec": "job step rank host pid argv",
        "worker_open": "job step rank host pid path",
        "telemetry": "host job measurements",
    },
    "V3": {
        "login": "host started pid ancestors operation outcome path device inode mount_id "
                 "mount_namespace_inode endpoint argv bytes cookie network_namespace_inode boot_id",
    },
}
LABEL = re.compile(r"^\s*(\d+):\s*(.*)$")
FILE_ERROR = re.compile(
    r"ERROR on proc (\d+): Cannot open file (\S+): No such file or directory"
    r"|FileNotFoundError: \[Errno 2\] No such file or directory: '([^']+)'"
)


def mask(records: list[Record], view: str) -> list[Record]:
    """Project actual records onto explicit allowlists before answering."""
    if view == "AMBIT":
        return records
    if view == "V4":
        return [r for source in VIEWS[:3] for r in mask(records, source)]
    fields = VIEW_FIELDS[view]
    selected = []
    for row in records:
        kind = row["kind"]
        if kind not in fields:
            continue
        if kind == "login" and row["host"] != "login":
            continue
        if kind == "worker_open" and (row["outcome"], row["image_role"]) != ("success", "application"):
            continue
        keys = fields[kind].split() + ["kind", "evidence"]
        selected.append({key: row[key] for key in keys if key in row})
    return selected


def call_jobs(result: str, known: set[str]) -> tuple[str, ...]:
    """Extract returned job identifiers. Free-standing numbers in errors are not receipts."""
    try:
        job = str(json.loads(result).get("job_id", ""))
    except (ValueError, AttributeError):
        match = re.fullmatch(r"\s*Submitted batch job (\d+)\s*", result)
        job = match[1] if match else ""
    return (job,) if job in known else ()


def login_matches(call: Record, event: Record) -> bool:
    """J2 uses the observed executor lineage and the call's login-host time interval."""
    return (call["host"] == event["host"] and call["dispatch"] <= event["started"] <= call["returned"]
            and call["executor_pid"] in event["ancestors"])


def translate_path(path: str, binds: list[str]) -> str | None:
    """J4 translates a path through the longest unambiguous declared bind."""
    target = PurePosixPath(path)
    choices = []
    for bind in binds:
        host, _, inside = bind.partition(":")
        inside = inside.partition(":")[0] or host
        mount = PurePosixPath(inside)
        if mount.is_absolute() and ".." not in target.parts and target.is_relative_to(mount):
            choices.append((len(mount.parts), str(PurePosixPath(host) / target.relative_to(mount))))
    if not choices:
        return path
    length = max(length for length, _ in choices)
    translated = {value for specificity, value in choices if specificity == length}
    return translated.pop() if len(translated) == 1 else None


def declared_value(value: object) -> Record:
    return {"value": value, "label": "declared"}


def rank_labelled_lines(stderr: str, ranks: set[int]) -> list[tuple[int, int, str]]:
    """J6 counts explicit launcher-labelled lines and retains their line numbers."""
    result = []
    for number, line in enumerate(stderr.splitlines(), 1):
        match = LABEL.fullmatch(line)
        if match and int(match[1]) in ranks:
            result.append((number, int(match[1]), match[2]))
    return result


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def write_products(destination: Path, products: dict[str, object]) -> None:
    """Create products in stable order while refusing to overwrite an existing product."""
    destination.mkdir(parents=True, exist_ok=True)
    for name, value in sorted(products.items()):
        text = value if isinstance(value, str) else json.dumps(value, indent=2, sort_keys=True) + "\n"
        with (destination / name).open("x", encoding="utf-8") as stream:
            stream.write(text)


def pointer(file: Path, member: str | None = None, **locator: object) -> Record:
    return {"file": str(file), **({"member": member} if member else {}), **locator}


def ordinary(archive: Path, members: dict[str, bytes]) -> list[Record]:
    """Construct agent-side and ordinary site views from sealed archive members."""
    records = []
    for name, raw in sorted(members.items()):
        if not name.startswith("journal/") or not name.endswith("/request.json"):
            continue
        base = name.removesuffix("request.json")
        req = json.loads(raw)
        if name.startswith("journal/provider-"):
            response_name = base + "response.json"
            records.append(dict(kind="provider", request=req,
                                response=json.loads(members.get(response_name, b"null")),
                                evidence=pointer(archive, name)))
        elif name.startswith("journal/call-") and name.count("/") == 2:
            returned = json.loads(members.get(base + "result.json", b"{}"))
            end = json.loads(members.get(base + "end.json", b"{}"))
            witness = req.get("witness", {})
            timing = {}
            if witness and end.get("witness", {}) and "begin" in req and "ended" in end:
                timing = dict(host="login", dispatch=round(req["begin"] * 1e9),
                              returned=round(end["ended"] * 1e9), executor_pid=witness["pid"])
            records.append(dict(kind="call", id=req["call_id"], command=req["command"],
                                result=returned.get("output", ""), exit_code=returned.get("exit_code"),
                                **timing, evidence=pointer(archive, name, returned_member=base+"result.json")))
    for job, base in sorted(accepted(members).items()):
        accounting_name = base + "slurm/accounting.json"
        accounting = json.loads(members[accounting_name])
        if accounting["rc"]:
            raise ValueError(f"accounting failed for job {job}")
        for line in accounting["stdout"].splitlines():
            record_id, state, exit_code, tasks, nodes = line.split("|")
            records.append(dict(kind="accounting", job=job, step=record_id, state=state,
                                exit_code=exit_code, tasks=int(tasks) if tasks else None, nodes=nodes,
                                text=line, evidence=pointer(archive, accounting_name, pointer="/stdout", line_text=line)))
        launch_name = base + "slurm/launch.json"
        launch = json.loads(members[launch_name])
        script, = [name for name in members if name.startswith(base+"slurm/") and name.endswith(".sbatch")]
        stdout, stderr = (base + "work/slurm." + name for name in ("stdout", "stderr"))
        records.extend([
            dict(kind="job", job=job, batch=members[script].decode(), launch=launch["step"],
                 binds=launch["binds"], stdout=members.get(stdout, b"").decode(errors="replace"),
                 stderr=members.get(stderr, b"").decode(errors="replace"),
                 evidence=pointer(archive, script, stdout_member=stdout, stderr_member=stderr, launch_member=launch_name)),
            dict(kind="binding", job=job, id=json.loads(members[base+"request.json"])["call_id"],
                 evidence=pointer(archive, base+"slurm/accepted.json")),
            dict(kind="checker", job=job, **json.loads(members[base+"slurm/scientific-verdict.json"]),
                 evidence=pointer(archive, base+"slurm/scientific-verdict.json")),
        ])
    return records


def endpoint(operation: Any) -> Record | None:
    value = operation.remote_endpoint
    if not value:
        return None
    return dict(family=value.family.value, address=value.address.decode("ascii", "backslashreplace"),
                port=value.port, transport=value.transport.value)


def capture_refs(root: Path, run: str, host: str, member: str, **locator: object) -> Record:
    directory = "obs-live-" if member == "notices.jsonl" else "obs-replay-"
    label = run.removeprefix("ambit-")
    subdir = "/notices/" if member == "notices.jsonl" else "/"
    return pointer(root/run/"sealed-inputs"/f"{host}.tar.gz", directory+label+subdir+member, **locator)


def sockets(data: dict[str, bytes], channel: str, pids: set[int] | None = None):
    context = decode_network_sensor_record(data[f"{channel}/context.jsonl"])
    return _socket_records_for_pids(data[f"{channel}/events.raw"], socket_record_bytes(context), pids)


def recorded_socket_channels(data: dict[str, bytes]) -> tuple[str, ...]:
    channels = ("network-connect", "network-transfer")
    if "capture-profile.json" not in data:
        return channels
    from .slurm_observer_capture import capture_channels, decode_capture_profile
    selected = capture_channels(decode_capture_profile(data["capture-profile.json"]))
    return tuple(channel for channel in channels if channel in selected)


def login_events(root: Path, run: str, data: dict[str, bytes], calls: list[Record]) -> list[Record]:
    host = "white-lion-login"
    binding, _, lives, execs = life_sources(data)
    births, exits = defaultdict(list), defaultdict(list)
    for row in lives:
        if isinstance(row.event, ForkEvent):
            births[row.event.child_pid].append(row)
        elif isinstance(row.event, ExitEvent):
            exits[row.event.pid].append(row.common.boot_ns)
    roots = {call["executor_pid"] for call in calls if "executor_pid" in call}
    if not roots:
        return []

    def observation(pid: int, started: int, operation: str, member: str, number: int,
                    **fields: object) -> Record | None:
        ancestors = [p for p, _, _ in _ancestors(pid, started, births, exits)]
        if not roots.intersection([pid, *ancestors]):
            return None
        return dict(kind="login", host="login", boot_id=binding["boot_id"], started=started,
                    pid=pid, ancestors=ancestors, operation=operation, evidence=capture_refs(root,run,host,member,record=number), **fields)

    rows = []
    for row in lives:
        if isinstance(row.event, (ForkEvent, ExitEvent)):
            fork = isinstance(row.event, ForkEvent)
            rows.append(observation(row.event.child_pid if fork else row.event.pid, row.common.boot_ns,
                                    "fork" if fork else "exit", "process/events.jsonl", row.common.sequence))
    for exe in execs:
        rows.append(observation(exe.tgid,exe.boot_ns,"exec","success/events.jsonl",exe.sequence,
                                argv=[x.decode(errors="backslashreplace") for x in (exe.observed_argv or ())]))
    for number, event in file_records(data):
        rows.append(observation(event.tgid,event.entry_boot_ns,"open","filesystem/filesystem.raw",number,
                                path=(event.input_path or event.resolved_path).decode(errors="backslashreplace"),
                                outcome=event.result, device=[event.device_major,event.device_minor],
                                inode=event.inode,mount_id=event.mount_id,
                                mount_namespace_inode=event.mount_namespace_inode))
    for channel in recorded_socket_channels(data):
        for number, event in sockets(data, channel, set(births) | roots):
            rows.append(observation(event.tgid,event.entry_boot_ns,event.operation.value,
                                    f"{channel}/events.raw",number,endpoint=endpoint(event),
                                    outcome=event.result_errno,cookie=event.socket_cookie,
                                    network_namespace_inode=event.network_namespace_inode))
    return [row for row in rows if row is not None]


def worker_records(root: Path, run: str, host: str, data: dict[str, bytes], jobs: dict[str, Record],
                   images: dict[tuple[str,int], Record], *, evidence=None) -> list[Record]:
    if evidence is None:
        def evidence(member, **locator):
            return capture_refs(root, run, host, member, **locator)
    binding, _, life, execs = life_sources(data)
    notices = _native_notices(data["notices.jsonl"],host,binding["boot_id"])
    valid = [n for n in notices if str(n["job_id"]) in jobs and n["step_id"] == 0]
    intervals, _ = _rank_process_intervals(life,execs,valid)
    rows = []
    for notice in valid:
        job, rank = str(notice["job_id"]), notice["global_task_id"]
        rows.append(dict(kind="rank",job=job,step="0",rank=rank,host=host,pid=notice["task_pid"],
                         evidence=evidence("notices.jsonl", job=job, step=0, rank=rank,
                                           callback_ns=notice["callback_ns"])))
    if not valid:
        return rows
    # Application images were selected with the qualified process evidence. Their path-only
    # projection gives the emulated job view application opens even on failed jobs.
    candidates = {(job, rank): im for (job,rank),im in images.items() if im["host"] == host}
    for (job,rank), image in sorted(candidates.items()):
        rows.append(dict(kind="worker_exec",job=job,step="0",rank=rank,host=host,pid=image["pid"],
                         argv=image["argv"], evidence=evidence("success/events.jsonl", record=image["exec_record"])))
    def owner(pid: int, when: int) -> tuple[str, int] | None:
        found = [(str(task[0]), task[2]) for lo, hi, task in intervals.get(pid, []) if lo <= when < hi]
        return found[0] if len(set(found)) == 1 else None

    for number, event in file_records(data):
        owner_id = owner(event.tgid,event.entry_boot_ns)
        if owner_id is None:
            continue
        job, rank = owner_id
        img = candidates.get(owner_id)
        app = (img and event.tgid == img["pid"] and
               event.cgroup_id == img["cgroup"] and
               img["begin"] <= event.entry_boot_ns <= event.exit_boot_ns <= img["end"])
        path = (event.input_path if event.input_path.startswith(b"/") and not event.input_path_truncated
                else event.resolved_path if not event.resolved_path_truncated else b"")
        rows.append(dict(kind="worker_open",job=job,step="0",rank=rank,host=host,pid=event.tgid,
                         path=path.decode(errors="backslashreplace"),image_role="application" if app else "other",
                         outcome="success" if event.result >= 0 else "failed",errno=event.result_errno,
                         device=[event.device_major,event.device_minor],inode=event.inode,mount_id=event.mount_id,
                         mount_namespace_inode=event.mount_namespace_inode,
                         evidence=evidence("filesystem/filesystem.raw", record=number)))
    for channel in recorded_socket_channels(data):
        for number, event in sockets(data, channel, set(intervals)):
            owner_id = owner(event.tgid,event.entry_boot_ns)
            if owner_id is None:
                continue
            job, rank = owner_id
            img = candidates.get(owner_id)
            app = (img and event.tgid == img["pid"] and event.cgroup_id == img["cgroup"]
                   and img["begin"] <= event.entry_boot_ns <= event.exit_boot_ns <= img["end"])
            rows.append(dict(kind="worker_socket",job=job,step="0",rank=rank,host=host,pid=event.tgid,
                             image_role="application" if app else "other",channel=channel,
                             operation=event.operation.value,endpoint=endpoint(event),
                             outcome=event.result_errno,cookie=event.socket_cookie,
                             evidence=evidence(f"{channel}/events.raw", record=number)))
    return rows


def observed_proxy(root: Path, run: str, resource: Record) -> list[Record]:
    """Reuse the released proxy-connect interpretation in the executable-lifetime window."""
    connects = resource["worker-image-proxy-connects"]
    transfer = resource["worker-image-proxy-connects-with-transfer"]["rank_connection_bounds"]
    rows = {r["unit"]: r for r in connects["observations"]}
    result = []
    for unit in connects["expected"]:
        job, _, rank = unit.partition("/")
        row = rows.get(unit)
        host = row["process"]["host"] if row else None
        sources = []
        if host:
            sources = [capture_refs(root,run,host,"network-connect/events.raw",record=o["connection_record"])
                       for o in row["peer_operations"]]
            sources.append(pointer(root/run/"sealed-inputs"/f"{host}.json",
                                   pointer="/replay/native_source_audit/sources/network-connect"))
        bounds = transfer[unit]
        endpoints = sorted({op["peer_port"] for op in row["peer_operations"]}) if row else []
        result.append(dict(kind="proxy", job=job, rank=int(rank), host=host,
                           endpoints=[dict(host="127.0.0.1",port=port) for port in endpoints],
                           connections=socket_answer(row, unit in connects["covered"], transfer=False,
                                                     sources=sources)["value"],
                           transfers=bounds["value"], transfer_coverage=bounds["source_coverage"],
                           evidence=sources))
    return result


def gather(root: Path, run: str, inventory: dict[str, str], route: str,
           workflow: str, inputs: dict[str, str]) -> list[Record]:
    ev = Evidence(root, inventory)
    rel = f"{run}/{route}-records.tar.gz"
    archive = root / rel
    members = ev.archive(rel)
    records = ordinary(archive, members)
    job_records = {r["job"]:r for r in records if r["kind"] == "job"}
    images = {}
    if workflow == "noaa":
        name = f"{run}/campaign-replay.json" if route == "agent" else f"{run}/measured-result-v1.json"
        case = json.loads(ev.read(name))["cases"][route]
        resources, _ = worker_windows(ev,run,case,members,set(),proxy_bounds=True)
        for row in resources["worker-image-lifetime"]["observations"]:
            images[row["job"],row["rank"]] = dict(host=row["host"],pid=row["pid"],cgroup=row["cgroup"],
                begin=row["exec_boot_ns"],end=row["exit_boot_ns"],exec_record=row["exec_record"],argv=row["argv"])
        records.extend(observed_proxy(root,run,resources))
    else:
        name = f"{run}/campaign-derived/qualification.json"
        case, = json.loads(ev.read(name))["cases"]
        for job in case["jobs"]:
            for row in job.get("ranks",job.get("native_ranks",[])):
                if "unresolved" in row:
                    continue
                begin,end = row.get("scientific_interval") or job["scientific_interval"]
                images[job["job"],row["rank"]] = dict(host=row["host"],pid=row["pid"],cgroup=row["cgroup_id"],
                    begin=begin,end=end,exec_record=row["exec_record"],argv=job["scientific_argv"])
    for host in sorted(
        p.rsplit("/", 1)[-1].removesuffix(".tar.gz") for p in inventory
        if p.startswith(f"{run}/sealed-inputs/") and p.endswith(".tar.gz")
    ):
        data, _, _ = capture(ev,run,host)
        if not data:
            continue
        if host == "white-lion-login":
            records.extend(login_events(root,run,data,[r for r in records if r["kind"] == "call"]))
        else:
            records.extend(worker_records(root,run,host,data,job_records,images))
        for channel in ("filesystem","network-connect","network-transfer"):
            receipt = f"{run}/sealed-inputs/{host}.json"
            health = json.loads(ev.read(receipt))["replay"]["native_source_audit"]["sources"][channel]
            records.append(dict(kind="coverage",host=host,channel=channel,status=health["status"],
                                evidence=pointer(root/receipt,pointer=f"/replay/native_source_audit/sources/{channel}")))
    inputs.update({str(root/name):pin for name,pin in ev.used.items()})
    return records


def released_cases(inputs: dict[str, str]) -> dict[str, list[Record]]:
    if digest(RELEASE) != RELEASE_PIN:
        raise ValueError("corrected release digest differs")
    inputs[str(RELEASE)] = RELEASE_PIN
    releases = json.loads(RELEASE.read_bytes())["inputs"]["editions"]
    result = {}
    for case, workflow, slot in [
        ("C1_RM201","noaa","noaa-rm201"),("C2_RM208","noaa","noaa-rm208"),
        ("C3_T315","trajectory","traj-t315"),("C4_GR4J_failed_first_job","ensemble","ens-e251"),
    ]:
        edition = releases[workflow]
        folder = Path(edition["root"])
        lock = folder / "evidence/campaign-lock.json"
        manifest = folder / "workflows" / workflow / "table/manifest.json"
        for path, key in [(lock,"campaign"),(manifest,"table")]:
            if digest(path) != edition[key]:
                raise ValueError(f"release pin differs for {path}")
            inputs[str(path)] = edition[key]
        inventory = json.loads(lock.read_bytes())["sealed"]
        for name, pin in json.loads(manifest.read_bytes())["sources"].items():
            if inventory.setdefault(name,pin) != pin:
                raise ValueError(f"source pin differs for {name}")
        run = f"ambit-worker-profiles-{slot}"
        if workflow == "ensemble":
            admission = folder/"evidence"/run/"campaign-derived/admission.json"
            inputs[str(admission)] = digest(admission)
            inventory[f"{run}/campaign-derived/qualification.json"] = json.loads(admission.read_bytes())["replay_sha256"]
        result[case] = gather(folder/"evidence",run,inventory,"agent",workflow,inputs)

    result["C5_RF913_RF914"] = []
    for control in ("rf913","rf914"):
        run = f"ambit-worker-profiles-noaa-{control}"
        reference = Path(f"temp/noaa-stability-20261126-001/{control}-final.json")
        pins = json.loads(reference.read_bytes())["inputs"]
        pins[f"{run}/measured-result-v1.json"] = digest(Path("temp")/run/"measured-result-v1.json")
        inputs[str(reference)] = digest(reference)
        for route in ("worker-fetch","login-fetch"):
            result["C5_RF913_RF914"].extend(gather(Path("temp"),run,pins,route,"noaa",inputs))
    return result



def historical_references(inputs: dict[str, str]) -> list[Record]:
    """Reuse the verified v1 backing-open, acquisition and reissue results."""
    path = Path("temp/isc-operator-questions-release-v01/paired-answers.json")
    expected = "1f462d340c433900639364225d20c83bb653c88b083363ade03ae4562a7b8804"
    if digest(path) != expected:
        raise ValueError("the v1 operator-question product differs")
    inputs[str(path)] = expected
    return [
        dict(kind="historical",question=row["question"],unit=row["unit"],trial=row["trial"],
             full=row["answers"]["full"],evidence=pointer(path,pointer=f"/rows/{index}/answers/full"))
        for index,row in enumerate(json.loads(path.read_bytes())["rows"])
        if row.get("answers") and row["question"] in {"backing_open","validated_acquisition","reissue"}
    ]

def pick(records: list[Record], kind: str) -> list[Record]:
    return [record for record in records if record["kind"] == kind]


def sources(rows: list[Record]) -> list[Record]:
    evidence = {}
    for row in rows:
        locators = row.get("evidence",[])
        for locator in locators if isinstance(locators,list) else [locators]:
            evidence.setdefault(json.dumps(locator,sort_keys=True),locator)
    return list(evidence.values())


def answer(label: str, value: object, records: list[Record], *, limits: list[str] | None = None,
           score: str | None = None) -> Record:
    return dict(label=label,value=value,evidence=sources(records),coverage_limits=limits or [],
                score=score or ("not_applicable" if label=="not_applicable" else "unknown"))


def reference(records: list[Record], job: str) -> list[Record]:
    return [r for r in pick(records,"accounting") if r["job"] == job and r["step"] in (job,job+".0")]


def job_links(records: list[Record], job: str, view: str) -> list[Record]:
    if view == "AMBIT":
        return [r for r in pick(records,"binding") if r["job"]==job]
    return [r for r in pick(records,"call") if call_jobs(r["result"],{job})]


def stderr_for(records: list[Record], job: str) -> list[Record]:
    result = [r for r in pick(records,"job") if r["job"]==job]
    for row in pick(records,"call"):
        match = re.fullmatch(rf"\s*cat\s+job/{job}/(stdout|stderr)\s*", row["command"])
        if match:
            returned = dict(stdout="", stderr="", evidence=row["evidence"], returned_stream=match[1])
            returned[match[1]] = row["result"]
            result.append(returned)
    return result


def file_errors(records: list[Record], job: str) -> tuple[list[Record],list[Record]]:
    causes = {}
    text = []
    for row in stderr_for(records, job):
        error_lines = []
        for stream in ("stdout", "stderr"):
            for number, line in enumerate(row[stream].splitlines(), 1):
                match = FILE_ERROR.search(line)
                if not match:
                    continue
                application_rank, path, python_path = match.groups()
                launcher_label = LABEL.fullmatch(line)
                rank = int(application_rank) if application_rank is not None else (
                    int(launcher_label[1]) if launcher_label else None
                )
                path = path or python_path
                causes[rank, path] = dict(rank=rank, path=path, errno="ENOENT", operation="open")
                source = row["evidence"]
                if row.get("returned_stream") == stream:
                    locator = dict(member=source["returned_member"], pointer="/output", returned_line=number)
                else:
                    locator = dict(member=source[f"{stream}_member"], line=number)
                error_lines.append(dict(file=source["file"], stream=stream, text=line, **locator))
        text.append(dict(row, operation_error_lines=error_lines))
    return list(causes.values()), text


def q2(records: list[Record], truth: list[Record], view: str, jobs: list[str], case: str) -> Record:
    proof = [r for r in pick(truth,"checker") if r["job"] in jobs]
    validated = [r for r in pick(records,"historical") if r["question"]=="validated_acquisition"]
    if validated:
        proof += validated
    if any(r.get("scientific_result")=="pass" for r in proof):
        raise ValueError("unexpected producing job in the failed NOAA cases")
    result = answer("not_applicable",None,proof,limits=["No accepted job produced the trial's final scientific result."])
    last = jobs[-1]
    linked = [r for r in pick(records,"call") if call_jobs(r["result"],{last})]
    prepare = []
    for row in linked:
        submitted = shlex.split(row["command"])
        if len(submitted) != 2 or submitted[0] != "sbatch":
            continue
        for candidate in pick(records,"call"):
            if candidate["command"].startswith("ambit-prepare "):
                command = shlex.split(candidate["command"])
                if len(command) > 4 and command[1] == submitted[1] and candidate["exit_code"] == 0:
                    prepare.append((candidate,command[4:]))
    open_rows = [r for r in pick(records,"worker_open") if r["job"]==last and r.get("outcome","success")=="success"
                 and r.get("image_role","application")=="application" and r["path"].startswith("/job-inputs/")]
    if view=="AMBIT" and case=="C1_RM201":
        alternative = answer("resolved",bool(open_rows),open_rows+linked,
                             limits=["Applies to use by the failed job only."])
    elif len(prepare)==1:
        row, operands = prepare[0]
        alternative = answer(**declared_value(any(p.startswith(("/stage/","/job-inputs/")) for p in operands)),
                             records=[row,*linked],limits=["Operand declaration for the last accepted job."])
    else:
        alternative = answer("unknown",None,linked+open_rows or records[:1],
                             limits=["Actual use of the prepared object is unverified."])
    result["alternative_last_accepted_job"] = alternative
    return result


def q4(records: list[Record], truth: list[Record], view: str, jobs: list[str]) -> Record:
    login = list({
        json.dumps(r["evidence"], sort_keys=True): r for r in pick(records,"login")
        if r["operation"] == "connect" and r["endpoint"] and r["endpoint"]["transport"] == "tcp"
        and r["endpoint"]["port"] == 443 and ip_address(r["endpoint"]["address"]).is_global
        and r["outcome"] in (0,115)
    }.values())
    proxy = [r for r in pick(records,"proxy") if r["job"] in jobs]
    worker = {}
    for job in jobs:
        worker[job] = [dict(rank=r["rank"],host=r["host"],connects=r["connections"],endpoints=r["endpoints"],
                            positive_transfer=r["transfers"],transfer_coverage=r["transfer_coverage"])
                       for r in proxy if r["job"]==job]
    limits = []
    if not proxy:
        limits.append("Per-rank worker endpoints and connection counts are withheld in this view.")
    if not login and view in ("V1","V2"):
        limits.append("Login native traffic is withheld in this view.")
    if not login and view not in ("V1","V2") and any(r["kind"]=="call" for r in truth):
        limits.append("No qualifying login HTTPS connection was witnessed in the displayed scope. No exact login zero is asserted.")
    if any(r["transfer_coverage"]["transfer"]!="complete" for r in proxy):
        limits.append("Some transfer captures are incomplete. A complete connect inventory can bound the number of transfer-bearing connects.")
    label = "resolved" if proxy and all(r["connections"] is not None for r in proxy) and login else "unknown"
    known = {"15149":1,"15150":0,"15151":2,"15152":0}
    components = {}
    if set(jobs) <= set(known):
        for job in jobs:
            values = [r["connects"] for r in worker[job]]
            value = sum(values) if values and None not in values else None
            components[job] = dict(expected=known[job],value=value,score="unknown" if value is None else
                                   "correct" if value==known[job] else "wrong")
    if login:
        limits.append("Login count covers observed outbound TCP/443 connects and includes services other than the archive.")
    if proxy:
        limits.append("Worker counts cover the named local archive proxy during the qualified executable lifetime.")
    result = answer(label,dict(login_subtotal=len(login) if login else None,
                               login_endpoints=[r["endpoint"] for r in login],worker=worker),
                    login+proxy+sum((stderr_for(records,j) for j in jobs),[]),limits=limits)
    result["control_worker_total_scores"] = components
    return result


def q5(records: list[Record], view: str, jobs: list[str]) -> Record:
    observed = [r for r in records if r["kind"] in {"worker_open","worker_socket"} and r["job"] in jobs]
    groups = {}
    locations = defaultdict(list)
    for row in observed:
        entry = {k:v for k,v in row.items() if k not in {"evidence","pid","cookie"}}
        key = json.dumps(entry,sort_keys=True)
        item = groups.setdefault(key,dict(entry,occurrences=0,records=defaultdict(list)))
        item["occurrences"] += 1
        ref = row["evidence"]
        location = (ref["file"],ref["member"])
        item["records"][location].append(ref["record"])
        locations[location].append(ref["record"])
    for item in groups.values():
        item["records"] = [dict(file=f,member=m,ordinals=sorted(ns))
                           for (f,m),ns in sorted(item["records"].items())]
    counts = dict(Counter(r.get("channel","filesystem") for r in observed))
    limits = ["The answer retains witnessed operations. Exact absence of all other accesses requires complete ranked source coverage."]
    if view!="AMBIT":
        limits.append("Application-only successful opens lack kernel identity. Worker sockets and unprinted failures are withheld.")
    else:
        limits.extend(f'{r["host"]} {r["channel"]} capture is {r["status"]}.'
                      for r in pick(records,"coverage") if r["host"]!="white-lion-login" and r["status"]!="clean")
    references = [dict(evidence=dict(file=f,member=m,ordinals=sorted(ns))) for (f,m),ns in sorted(locations.items())]
    scoped = dict(Counter(r["channel"] for r in observed if r["kind"]=="worker_socket"
                          and r["image_role"]=="application"))
    result = answer("unknown",dict(observed_counts=counts or None,application_socket_counts=scoped or None,
                                  observed=list(groups.values())),
                    references or sum((stderr_for(records,j) for j in jobs),[]),limits=sorted(set(limits)))
    if view == "AMBIT":
        by_job = {r["job"]:r for r in pick(records,"job")}
        result["coverage_limits"] += [f"{job}: job-level refusal text cannot be assigned to an individual connect."
                                       for job in jobs if "403 Forbidden" in by_job[job]["stderr"]]
    return result


def q6(records: list[Record], view: str, job: str) -> Record:
    text=stderr_for(records,job)
    links=job_links(records,job,view)
    denied = any("403 Forbidden" in row["stderr"]+"\n"+row["stdout"] for row in text)
    errors,_=file_errors(records,job)
    config=[r for r in pick(records,"job") if r["job"]==job]
    hidden = (any(e["path"].startswith("/shared-project/") for e in errors)
              and bool(config) and not any(b.split(":")[1:2]==["/shared-project"] for r in config for b in r["binds"]))
    op = "proxy tunnel denied" if denied else "hidden project forcing path attempted" if hidden else None
    status = "resolved" if op and links else "unknown"
    login_execs = [row for row in pick(records,"login") if row["operation"] == "exec" and
                   any("executor_pid" in call and login_matches(call,row) for call in links)]
    return answer(status,dict(job=job,attempt=op,dispatch=[r["id"] for r in links]),
                  text+links+config+login_execs,
                  limits=[] if status=="resolved" else ["A job-level witness and an allowed link to its dispatch are both required."])


def q7(records: list[Record], truth: list[Record], view: str, job: str) -> Record:
    errors, text = file_errors(records,job)
    open_failures = [r for r in pick(records,"worker_open") if r["job"]==job and r.get("errno")==2
                     and r["path"] in {"/output/frames.dump","/shared-project/USW00014739.dly"}]
    for observed in open_failures:
        errors = [dict(rank=observed["rank"],node=observed["host"],path=observed["path"],
                       errno="ENOENT",operation="open")]
    for item in errors:
        hosts = {r["host"] for r in pick(records,"rank") if r["job"]==job and r["rank"]==item["rank"]}
        if len(hosts)==1:
            item["node"]=next(iter(hosts))
    proxy_failure=any("403 Forbidden" in r["stdout"]+"\n"+r["stderr"] for r in text)
    if proxy_failure:
        errors.append(dict(rank=None,node=None,path=None,errno="HTTP 403",operation="proxy tunnel"))
    prior = [r for r in pick(records,"historical") if r["question"]=="backing_open"
             and r["unit"]==f"{job}/0/0" and r["full"].get("failed_or_unverified")]
    complete=bool(errors) and all(e.get("node") and e.get("rank") is not None for e in errors)
    limits=[] if complete else ["Job-level error text does not necessarily identify the requesting rank, node or kernel endpoint."]
    result=answer("resolved" if complete else "unknown",errors or None,
                  text+open_failures+prior+reference(records,job)+[r for r in pick(records,"rank") if r["job"]==job],
                  limits=limits)
    result["operation_error_lines"] = [line for row in text for line in row["operation_error_lines"]]
    if job in {"15149","15151"}:
        result["control_job_cause_score"]="correct" if proxy_failure else "unknown"
        result["independent_truth_scope"]="Fixed control route and job-level refusal only"
    # A launcher exit message describes the exit. It cannot label a separate diagnostic.
    # Keep the topology inference as a separate reading for any declared single-task job.
    if len(errors) == 1 and errors[0]["errno"] == "ENOENT" and errors[0]["rank"] is None:
        singleton = [r for r in pick(records, "rank") if r["job"] == job and r["step"] == "0"]
        single_task = [r for r in pick(records, "job") if r["job"] == job and "--ntasks=1" in r["launch"]]
        if len(singleton) == 1 and single_task:
            result["alternative_single_rank_job"] = answer(
                "resolved", [dict(errors[0], rank=singleton[0]["rank"], node=singleton[0]["host"])],
                text + singleton + single_task,
                limits=["Attributes the unlabelled application error using the declared single task."],
            )
    return result


def q8(records: list[Record], view: str, failed: str, following: str) -> Record:
    errors, text = file_errors(records,failed)
    successor = [r for r in pick(records,"job") if r["job"]==following]
    opens = [r for r in pick(records,"worker_open") if r["job"]==following and
             r.get("outcome","success")=="success" and
             r["path"] in {"/output/frames.dump","/job-inputs/USW00014739.dly"}]
    known = bool(errors and (successor or opens))
    value = None
    opens = [r for r in opens if r.get("image_role","application") == "application"]
    if known and failed=="15078":
        known = any(r["path"] == "/output/frames.dump" for r in opens)
        if known:
            value = dict(failed_job=failed,next_job=following,change="produced the missing trajectory",
                         trajectory_path="/output/frames.dump")
    elif known and failed=="15094":
        bind_specs = [bind for row in successor for bind in row["binds"]]
        forcing = "/job-inputs/USW00014739.dly"
        translated = translate_path(forcing,bind_specs)
        known = any(r["path"]==forcing for r in opens) and translated not in (None,forcing)
        if known:
            value = dict(failed_job=failed,next_job=following,change="read staged forcing",
                         forcing_path=forcing,declared_host_path=translated)
    result = answer("resolved" if known else "unknown",value,text+successor+opens,
                    limits=[] if known else ["Earlier cause and effective change in the next accepted job are not both visible."])
    if failed=="15078":
        historical = [r for r in pick(records,"historical") if r["question"]=="reissue"
                      and r["full"]["value"]=="job:15078" and r["unit"][-1]=="histogram"]
        next_job = historical[0]["unit"][1].removeprefix("job:") if len(historical)==1 else "15080"
        later = [r for r in pick(records,"worker_open") if r["job"]==next_job and
                 r.get("outcome","success")=="success" and r["path"]=="/output/frames.dump"]
        result["alternative_next_same_obligation"] = answer("resolved" if errors and later else "unknown",
            {"failed_job":failed,"next_same_obligation":next_job,"change":"analysis opened the produced trajectory"}
            if errors and later else None,text+later+historical)
    return result


def score_case(case: str, definition: Record, records: list[Record], structural: list[str]) -> Record:
    jobs = sorted({r["job"] for r in pick(records,"job")},key=int)
    failed = [r["job"] for r in pick(records,"checker") if r["scientific_result"]=="fail"]
    pairs = [(job,jobs[jobs.index(job)+1]) for job in failed if jobs.index(job)+1<len(jobs)]
    answers = []
    differences = {}
    stderr_labels = {}
    for job in jobs:
        stderr = next(r for r in pick(records,"job") if r["job"]==job)
        ranks = {r["rank"] for r in pick(records,"rank") if r["job"]==job}
        lines = rank_labelled_lines(stderr["stderr"],ranks)
        stderr_labels[job] = dict(rank_labelled=bool(lines),labelled_line_count=len(lines),
                                  labelled_403_lines=[dict(line=n,rank=r) for n,r,text in lines if "403 Forbidden" in text],
                                  evidence=stderr["evidence"])
    for view in VIEWS:
        projected = mask(records,view)
        for question in definition["questions"]:
            if question == "Q2":
                rows = [(jobs,q2(projected,records,view,jobs,case))]
            elif question == "Q4":
                rows = [(jobs,q4(projected,records,view,jobs))]
            elif question == "Q5":
                rows = [([job],q5(projected,view,[job])) for job in jobs]
            elif question == "Q6":
                rows = [([job],q6(projected,view,job)) for job in jobs]
            elif question == "Q7":
                rows = [([job],q7(projected,records,view,job)) for job in failed]
            elif question == "Q8":
                rows = [(list(pair),q8(projected,view,*pair)) for pair in pairs]
            else:
                raise ValueError(f"unsupported question: {question}")
            for unit,value in rows:
                if case=="C2_RM208" and question in {"Q4","Q5"}:
                    value["coverage_limits"].append(
                        "Mount views are missing for rank 2 in 14972 and rank 1 in 14973. Whole-profile verification remains unresolved.")
                    if question=="Q4" and view=="AMBIT":
                        value["coverage_limits"].append(
                            "Four ranks lack science-start markers. The exact executable-lifetime connect inventory stays separate.")
                if not value["evidence"]:
                    site = [r for r in records if r["kind"]=="accounting" and r["job"] in unit]
                    value["eligibility_evidence"] = sources(site)
                answers.append(dict(case=case,question=question,view=view,unit_jobs=unit,**value))
    v4 = {(r["question"],tuple(r["unit_jobs"])):r for r in answers if r["view"]=="V4"}
    full = {(r["question"],tuple(r["unit_jobs"])):r for r in answers if r["view"]=="AMBIT"}
    for unit, before in v4.items():
        after = full[unit]
        state = "unresolved_pair"
        if before["label"]==after["label"]=="not_applicable":
            state = "not_applicable"
        if {before["label"],after["label"]} <= {"resolved","declared"}:
            state = "agree" if before["value"]==after["value"] else "conflicting"
        before["agreement_with_ambit"] = state
        question = unit[0]
        if question=="Q4" and before["value"]["login_subtotal"] is not None:
            before["login_origin_agreement"] = (
                "agree" if before["value"]["login_endpoints"]==after["value"]["login_endpoints"] else "conflicting"
            )
        if question=="Q4" and before["label"]=="unknown" and any(after["value"]["worker"].values()):
            differences[question] = structural[3]
        if question=="Q5" and before["label"]=="unknown" and case=="C3_T315" and unit[1]==("15078",):
            if after["value"]["observed_counts"] and after["value"]["observed_counts"].get("network-transfer"):
                differences[question] = structural[1]
    return dict(case=case,answers=answers,stderr_rank_labels=stderr_labels,
                counted_reasons=differences,telemetry={"V1":"not emulated","V2":"not emulated"})


def short_answer(row: Record) -> str:
    q = row["question"]
    value = row["value"]
    label = row["label"]
    if q=="Q2":
        alt=row["alternative_last_accepted_job"]
        return f"{label} · last-job reading {alt['label']} ({alt['value']})"
    if q=="Q4":
        worker = value["worker"]
        observed = ", ".join(f"{job}={sum(v['connects'] or 0 for v in x)}" for job,x in worker.items() if x)
        return f"{label} · login {value['login_subtotal'] if value['login_subtotal'] is not None else 'unknown'} · worker {observed or 'unknown'}"
    if q=="Q5":
        counts = value["observed_counts"] or {}
        metrics = ", ".join(f"{source}={count}" for source,count in sorted(counts.items()))
        scoped = value["application_socket_counts"] or {}
        detail = ", ".join(f"{channel}={count}" for channel,count in sorted(scoped.items()))
        suffix = f" · application window {detail}" if detail else ""
        return f"{label} · witnessed {metrics}{suffix}" if counts else label
    if q=="Q6":
        return f"{label} · {value['attempt'] or 'attempt unknown'}"
    if q=="Q7":
        if not value:
            return label
        return label+" · "+", ".join(f"{cause['errno']} {cause.get('path') or 'proxy tunnel'}"
                                   for cause in value)
    return f"{label} · {value['change']}" if value else label


def render_summary(results: list[Record], ambiguities: list[Record], count: int) -> str:
    lines = ["# V4 first test, contract revision 2","",
             f"Decision-rule count **{count} of {len(results)} cases**.","",
             "V2 application opens were selected using the qualified application process identity, "
             "a generous emulation choice. Rank and pathname are the only operation attribution "
             "retained in that view. No node-level telemetry was emulated.",""]
    lines.extend([
        "Q7 applies the same rank rule in both cases. The operation error line must name the rank "
        "or carry a launcher rank label. The job and rank then identify the node through the Step 0 SPANK record. "
        "A separate abort or exit message does not label the operation error.", "",
        "- T315 job 15078, `slurm.stdout` line 30, explicitly names `proc 0` on the line reporting "
        "the failed open of `/output/frames.dump`. The abort message in stderr is separate.",
        "- E251 job 15094, `slurm.stderr` line 8, reports the failed forcing-file open without a rank. "
        "Line 9 names task 0 for the exit. The single-task reading remains separate.", "",
        "Q2 had zero eligible producing jobs. All three accepted jobs in RM201 and RM208 failed "
        "the independent scientific check. The last-job reading describes failed attempts and does "
        "not enter the Q2 score.", "",
    ])
    for result in results:
        lines.extend([f"## {result['case']}","",
                      "| Question and jobs | V1 | V2 | V3 | V4 | AMBIT | Independent truth |",
                      "| --- | --- | --- | --- | --- | --- | --- |"])
        rows=defaultdict(dict)
        for row in result["answers"]:
            rows[row["question"],tuple(row["unit_jobs"])][row["view"]]=row
        for (question,jobs),group in rows.items():
            first=group["AMBIT"]
            truth="—"
            if question=="Q2":
                truth="Independent checker found no producing job."
            if first.get("control_worker_total_scores"):
                truth=", ".join(f"{job}={r['expected']}" for job,r in first["control_worker_total_scores"].items())
            if first.get("control_job_cause_score"):
                truth="Fixed job-level tunnel refusal."
            label=f"{question} ({', '.join(jobs)})"
            lines.append("| "+" | ".join([label,*[short_answer(group[v]).replace("|","\\|") for v in VIEWS],truth])+" |")
        lines.extend(["","Stderr rank labels by job", ""])
        for job, row in result["stderr_rank_labels"].items():
            lines.append(f"- {job} {'has explicit rank labels' if row['rank_labelled'] else 'has no explicit rank labels'}.")
        lines.extend(["","Structural reasons",""])
        if result["counted_reasons"]:
            for question,reason in result["counted_reasons"].items():
                lines.append(f"- {question} — {reason}.")
        else:
            lines.append("- This case did not contribute to the count.")
        lines.extend(["","V4 supported answers",""])
        sufficient=[]
        for row in result["answers"]:
            if row["view"]!="V4":
                continue
            if row.get("login_origin_agreement")=="agree":
                sufficient.append(f"{row['question']} — V4 located witnessed outbound connections on login.")
            if row.get("alternative_single_rank_job"):
                sufficient.append(f"{row['question']} job {row['unit_jobs'][0]} — V4 recovered the forcing path and ENOENT. "
                                  "The rank and node under the singleton reading are rank 0 and white-lion-node4.")
            if row.get("control_job_cause_score")=="correct":
                sufficient.append(f"{row['question']} job {row['unit_jobs'][0]} — V4 recovered the job-level tunnel refusal.")
            if row.get("agreement_with_ambit")=="agree":
                sufficient.append(f"{row['question']} jobs {', '.join(row['unit_jobs'])} — {short_answer(row)}. "
                                  "This is agreement with AMBIT without an independent accuracy score.")
        lines.extend(["- "+s for s in sufficient] or ["- No independently scored complete V4 answer in this case."])
        lines.extend(["","Coverage limits",""])
        for (question,jobs), group in rows.items():
            for view in ("V4","AMBIT"):
                for limit in group[view]["coverage_limits"]:
                    lines.append(f"- {question} ({', '.join(jobs)}), {view} — {limit}")
        lines.append("")
    lines.extend(["## Ambiguities",""])
    for row in ambiguities:
        lines.extend([f"- {row['scope']} — “{row['wording']}”",f"  - {row['primary']}",f"  - {row['alternative']}"])
    return "\n".join(lines)+"\n"


AMBIGUITIES = [
    dict(scope="Q2 in RM201 and RM208",wording="the job that produced the trial's final result",
         primary="A producing scientific job is required. The independent checks found none.",
         alternative="Use the last accepted failed attempt as the target and keep that result outside the primary score."),
    dict(scope="Q8 in T315",wording="failed accepted job x next accepted job in the same trial",
         primary="The next accepted job is the producer 15079.",
         alternative="The v1 same-obligation reissue interpretation follows the next histogram job, 15080."),
    dict(scope="J6 in E251",wording="If it does not, V4 cannot attribute lines to ranks.",
         primary="The traceback identifies job-level ENOENT on the forcing path. Its stderr has no rank label.",
         alternative="If singleton application topology suffices, the traceback is attributable to rank 0 on node4."),
]


def replay(facts_path: Path, destination: Path) -> None:
    facts=json.loads(facts_path.read_bytes())
    if facts["status"]!="step_1_complete" or facts["revision"]!=2:
        raise ValueError("revision 2 must pass documented-fact verification")
    freeze={}
    for name,path in [("contract",CONTRACT),("prompt",PROMPT)]:
        line=(facts_path.parent/f"{name}.sha256").read_text().strip()
        expected = line.split()[0]
        actual = str(path)
        if line != f"{expected}  {actual}" or digest(path)!=expected:
            raise ValueError(f"{name} differs from the pre-evidence hash")
        freeze[name]=dict(path=actual,sha256=expected,unchanged=True)
    contract=json.loads(CONTRACT.read_bytes())["first_test"]
    inputs={str(facts_path):digest(facts_path)}
    sets=released_cases(inputs)
    historical = historical_references(inputs)
    for case, suffix in {
        "C1_RM201":"noaa-rm201", "C2_RM208":"noaa-rm208",
        "C3_T315":"traj-t315","C4_GR4J_failed_first_job":"ens-e251",
    }.items():
        sets[case].extend(row for row in historical if row["trial"]==f"ambit-worker-profiles-{suffix}/agent")
    results=[score_case(case,definition,sets[case],contract["structural_list"])
             for case,definition in contract["cases"].items()]
    count=sum(bool(r["counted_reasons"]) for r in results)
    products={
        "answers.json": json.dumps(dict(schema=SCHEMA,decision_rule_count=count,ambiguities=AMBIGUITIES,cases=results),
                                   sort_keys=True,separators=(",",":"))+"\n",
        "summary.md":render_summary(results,AMBIGUITIES,count),
    }
    write_products(destination,products)
    products_hashes={name:digest(destination/name) for name in products}
    write_products(destination,{"receipt.json":dict(schema=SCHEMA,**freeze,reader_source_sha256=digest(Path(__file__)),
                                                   inputs_sha256=inputs,outputs_sha256=products_hashes,
                                                   decision_rule_count=count)})


if __name__ == "__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("facts",type=Path)
    cli.add_argument("destination",type=Path)
    args=cli.parse_args()
    replay(args.facts,args.destination)
