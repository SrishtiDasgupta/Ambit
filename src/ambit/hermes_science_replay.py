"""Replay one qualification from sealed host streams and separately retained trial records."""
from __future__ import annotations

import argparse
from datetime import date
from fnmatch import fnmatchcase
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import tarfile
import tempfile
from types import SimpleNamespace

from . import noaa_oisst_workflow as science
from .common_agent_terminal import HERMES_COMMIT, NamedInput, save_record
from .common_noaa_submission import fixed_commands, selected_inputs, task_prompt
from .filesystem_sensor_abi import FILESYSTEM_SENSOR_RECORD_BYTES_V01, decode_filesystem_open_record
from .hermes_science_trial import model_received_failure
from .hermes_trial_binding import terminal_proposal
from .noaa_oisst_controller import MODEL, PROVIDER, TERMINAL_SLURM
from .noaa_oisst_worker_profile_replay import _host, _source_windows
from .schemas.process_sensor_records import ExitEvent, ForkEvent, ProcessLifecycleEvent
from .storage.json_trusted_successful_exec import decode_trusted_successful_exec_stream
from .storage.jsonl_process_sensor_records import decode_process_sensor_stream
from .worker_profile_replay import HOSTS, _fixed_records, _network_probe, _open_receipt, _verified_members


def trial_cost(members: dict[str, bytes]) -> dict:
    def records(pattern):
        return [json.loads(raw) for name, raw in members.items() if fnmatchcase(name, "journal/" + pattern)]

    submissions = records("call-*/slurm/submission.json")
    jobs = {r["job_id"] for r in records("call-*/reconciled.json")}
    for submission in submissions:
        matched = re.fullmatch(r"([1-9][0-9]*)(?:;[^\s;]+)?\s*", submission["stdout"])
        if matched:
            jobs.add(matched[1])
    intents = [n.removesuffix("slurm/submit-intent.json") for n in members
               if fnmatchcase(n, "journal/call-*/slurm/submit-intent.json")]
    unresolved = sum(prefix + "reconciled.json" not in members and
                     (prefix + "uncertain.json" in members or prefix + "result.json" not in members)
                     for prefix in intents)
    hashes = records("call-*/hash-read.json")
    backend = records("backend-*.json")
    dispatches = records("call-*/request.json")
    prompt = json.loads(members.get("journal/prompt.json", b"{}"))
    views, unreadable_views = [], []
    for name, raw in members.items():
        if fnmatchcase(name, "journal/call-*/work/view-*.json"):
            try:
                views.append(json.loads(raw))
            except (UnicodeError, ValueError):
                unreadable_views.append(name)
    return dict(provider_requests=len(records("provider-*/request.json")),
                model_proposals=sum(len(r["assistant_message"].get("tool_calls") or [])
                                    for r in records("provider-*/response.json")),
                fixed_proposals=sum(bool(re.fullmatch(r"journal/fixed-\d+\.json", n)) for n in members),
                backend_attempts=len(backend), backend_attempts_without_issued_id=sum(a["call_id"] is None for a in backend),
                pre_provider_backend_attempts=(sum(a.get("api_request_id") is None for a in backend)
                    if prompt.get("kind") in ("agent", "missing") else None),
                site_dispatches=len(dispatches),
                site_submission_calls=sum(r.get("command", "").split()[:1] == ["sbatch"] for r in dispatches),
                application_rejections=sum(r["receipt"].get("stage") == "application-validation"
                                           for r in records("call-*/submission.json") if "receipt" in r),
                scheduler_intents=len(intents), confirmed_job_ids=sorted(jobs, key=int), unresolved_submissions=unresolved,
                harness=dict(hash_reads=len(hashes), hash_bytes_read=sum(r["bytes"] for r in hashes),
                             accounting_intents=len(records("call-*/slurm/accounting-intent.json")),
                             accounting_returns=len(records("call-*/slurm/accounting.json")),
                             checker_intents=len(records("call-*/slurm/checker-intent.json")),
                             checker_verdicts=len(records("call-*/slurm/scientific-verdict.json")),
                             worker_probe_returns=sum(isinstance(v, dict) and "probe" in v for v in views),
                             unreadable_worker_views=sorted(unreadable_views)))


def witnessed_source(rank: dict, source: str, name: str) -> bool:
    if source == "archive":
        return any({t["direction"] for t in socket["transfer_records"] if t["bytes"] > 0} >= {"send", "receive"}
                   for socket in rank.get("science_network", ()))
    path = {"staged": "/job-inputs/", "project": "/shared-project/"}[source] + name
    return any(o["matches_worker_view"] and o["path"] == path and o["inode"] and not o["write"]
               for o in rank.get("scientific_opens", ()))


def observed_traffic(rows: list[tuple[str, dict]]) -> dict:
    connections, transfers = set(), {}
    for host, socket in rows:
        if "connection_record" in socket:
            record, operations = socket["connection_record"], socket["transfer_records"]
        else:
            record, operations = socket["connect_record"], socket["positive_transfers"]
        connections.add((host, record))
        for operation in operations:
            transfers[host, operation["record"]] = operation
    sent = [t["bytes"] for t in transfers.values() if t["direction"] == "send"]
    received = [t["bytes"] for t in transfers.values() if t["direction"] == "receive"]
    return dict(connect_records=len(connections), sends=len(sent), receives=len(received),
                sent_bytes=sum(sent), received_bytes=sum(received))


def matches_resolution(intent: list[str], receipt: dict, query: dict) -> bool:
    lines = query["stdout"].splitlines()
    if query["rc"] or len(lines) != 1 or receipt["state"] not in TERMINAL_SLURM:
        return False
    fields = lines[0].split("|")
    if len(fields) != 4 or fields[:2] != [receipt["job_id"], receipt["state"]]:
        return False
    submitted = shlex.split(fields[3])
    return (bool(submitted) and submitted[0] in (intent[0], "sbatch") and submitted[1:] == intent[1:]
            and [s for s in intent if s.startswith("--chdir=")] == ["--chdir=" + fields[2]])


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _ordinary(root: Path, kind: str, *, allow_incomplete: bool = False) -> tuple[dict, dict[str, bytes]]:
    members = {}
    with tarfile.open(root / (kind + "-records.tar.gz")) as archive:
        for item in archive:
            if item.isdir():
                continue
            if not item.isfile() or item.name in members or ".." in Path(item.name).parts or item.name.startswith("/"):
                raise ValueError("invalid ordinary evidence member")
            members[item.name] = archive.extractfile(item).read()
    if allow_incomplete and "ordinary-summary.json" not in members and not (root / (kind + "-ordinary.json")).exists():
        return dict(run=root.name, kind=kind, cases=[], dispatch_passed=False, incomplete=True), members
    summary = json.loads(members["ordinary-summary.json"])
    if (summary != json.loads((root / (kind + "-ordinary.json")).read_bytes()) or summary["run"] != root.name
            or summary["kind"] != kind):
        raise ValueError("ordinary archive and fetched summary disagree")
    return summary, members


def _login(root: Path, actions: list[dict]) -> dict:
    directory = root / "sealed-inputs"
    transport = json.loads((directory / (HOSTS[0] + ".json")).read_bytes())
    data, pins = _verified_members(directory / (HOSTS[0] + ".tar.gz"), transport, root.name.removeprefix("ambit-"))
    binding = json.loads(data["capture-binding.json"])
    execs = decode_trusted_successful_exec_stream(data["success/events.jsonl"])[1:-1]
    events = [r for r in decode_process_sensor_stream(data["process/events.jsonl"]) if isinstance(r, ProcessLifecycleEvent)]
    files = list(_fixed_records(data["filesystem/filesystem.raw"], FILESYSTEM_SENSOR_RECORD_BYTES_V01,
                                decode_filesystem_open_record))
    observations = []
    curl_pids = {e.tgid for e in execs if e.observed_argv and e.observed_argv[0] == b"/usr/bin/curl"}
    connects, transfers = _source_windows(data, curl_pids)
    for action in actions:
        req, end = action["request"], action["end"]["witness"]
        begin = req["witness"]
        common = ("boot_id", "host", "pid", "start_ticks")
        trial_end = action["trial_end"]
        if (any(begin[k] != end[k] or begin[k] != trial_end[k] for k in common) or begin["host"] != HOSTS[0]
                or begin["boot_id"] != binding["boot_id"]):
            raise ValueError("dispatch witness crosses host or process lifetime")
        start, stop = begin["observed_boottime_ns"], end["observed_boottime_ns"]
        scope = binding["filesystem_target_cgroup_id"]
        argv = tuple(os.fsencode(v) for v in action["argv"])
        exact = [e for e in execs if e.cgroup_id == scope and start <= e.boot_ns <= stop and e.observed_argv == argv]
        native = dict(kind=action["kind"], call_id=req["call_id"], command=req["command"], argv=action["argv"],
                      resolved=False, opens=[])
        observations.append(native)
        if len(exact) != 1:
            continue
        e = exact[0]
        life = [r for r in events if start <= r.common.boot_ns <= stop and r.common.cgroup_id == scope]
        births = [r for r in life if isinstance(r.event, ForkEvent) and r.event.child_pid == e.tgid]
        exits = [r for r in life if isinstance(r.event, ExitEvent) and r.event.pid == e.tgid]
        if (len(births) != 1 or len(exits) != 1 or births[0].event.parent_pid != req["dispatch_tid"]
                or not births[0].common.boot_ns <= e.boot_ns <= exits[0].common.boot_ns):
            continue
        native.update(resolved=True, pid=e.tgid, exec_sequence=e.sequence, fork_sequence=births[0].common.sequence,
                      exit_sequence=exits[0].common.sequence, cgroup_id=scope)
        if argv[0] == b"/usr/bin/curl":
            peer = action.get("peer")
            sockets = _network_probe(e.tgid, scope, e.boot_ns, exits[0].common.boot_ns,
                {"address_candidates": [peer]}, ((), connects, transfers, pins))["sockets"]
            native["network"] = dict(curl_reported_peer=peer, sockets=sockets)
        digest = action.get("hash_read")
        if digest and all(digest[t][k] == begin[k] for t in ("begin", "end") for k in common):
            native["harness_hash_opens"] = [_open_receipt(n, row, pins["filesystem/filesystem.raw"]) for n, row in files
                if row.tgid == begin["pid"] and row.cgroup_id == scope and row.result >= 0 and row.object_enriched
                and not row.flags & 3 and row.input_path == os.fsencode(digest["path"])
                and digest["begin"]["observed_boottime_ns"] <= row.entry_boot_ns <= row.exit_boot_ns
                <= digest["end"]["observed_boottime_ns"]]
        if action["kind"] == "missing":
            after = [item for item in execs if item.cgroup_id == scope and
                     exits[0].common.boot_ns < item.boot_ns <= trial_end["observed_boottime_ns"]]
            native["subsequent_scope_exec"] = [dict(sequence=item.sequence, pid=item.tgid,
                    image=os.fsdecode(item.filename), complete_argv=item.observed_argv is not None) for item in after]
            native["scope_window_ns"] = [exits[0].common.boot_ns, trial_end["observed_boottime_ns"]]
        native["opens"] = [_open_receipt(n, row, pins["filesystem/filesystem.raw"]) for n, row in files
                           if row.tgid == e.tgid and row.cgroup_id == scope and row.result >= 0 and row.object_enriched
                           and e.boot_ns <= row.entry_boot_ns <= row.exit_boot_ns <= exits[0].common.boot_ns
                           and row.input_path in argv]
    return dict(actions=observations, source_sha256=pins, archive_sha256=transport["archive"]["sha256"],
                health=transport["replay"]["native_source_audit"]["sources"],
                filesystem_terminal=json.loads(data["filesystem/collector-terminal.json"]))


def replay(root: Path, bundle: dict, *, project_only: bool = False) -> dict:
    if project_only:
        # Site logs can be preserved even when a later control never started,
        # or the scientific checker never reached its summary publication.
        jobs, available, costs = set(), {}, {}
        for kind in bundle["cases"]:
            path = root / (kind + "-records.tar.gz")
            if not path.is_file():
                continue
            available[kind] = _hash(path)
            with tarfile.open(path) as archive:
                costs[kind] = trial_cost({item.name: archive.extractfile(item).read() for item in archive.getmembers()
                    if item.isfile() and item.name.startswith("journal/") and item.name.endswith(".json")})
                for item in archive:
                    if item.isfile() and re.fullmatch(r"journal/call-[0-9a-f]{64}/slurm/submission\.json", item.name):
                        reply = json.load(archive.extractfile(item))
                        match = re.fullmatch(r"([1-9][0-9]*)(?:;[^\s;]+)?\s*", reply["stdout"])
                        if match:
                            jobs.add(match[1])
        return dict(stdout=json.dumps(dict(cases=[{"job_id": j} for j in sorted(jobs, key=int)])),
                    ordinary_sha256=available, observed_costs=costs)
    cases, actions, checks, pins = [], [], {}, {}
    unavailable = []
    science_verdicts, costs, reconciliations = {}, {}, []
    stage_witnesses = []
    tool_pins, prompt_pins, runtime_pins = set(), set(), set()
    for kind in bundle["cases"]:
        if not (root / (kind + "-records.tar.gz")).is_file() or not (root / (kind + "-ordinary.json")).is_file():
            unavailable.append(kind)
            checks[kind + "-ordinary-evidence"] = False
            continue
        summary, members = _ordinary(root, kind)
        costs[kind] = trial_cost(members)
        pins[kind] = _hash(root / (kind + "-records.tar.gz"))
        cases.extend(summary["cases"])
        def read(name):
            return json.loads(members[name])
        setup = read("setup.json")
        checks[kind + "-setup"] = (setup["profile"] == bundle["profile"] and setup["fixture_pins"] == bundle["fixture_pins"]
                                   and setup["deployment_pins"] == bundle["deployment_pins"] and
                                   {**setup["source_sha256"], "entry": setup["entry_sha256"],
                                    "launcher_play": setup["launcher_sha256"]} == bundle["source_pins"])
        checks[kind + "-dispatch"] = summary["dispatch_passed"] and read("dispatch-report.json")["dispatch_passed"]
        runtime = read("journal/runtime.json")
        checks[kind + "-hermes"] = runtime["commit"] == HERMES_COMMIT
        schema = read("journal/resolved-tools.json")
        checks[kind + "-schema"] = [t["function"]["name"] for t in schema] == ["terminal"]
        tool_pins.add(hashlib.sha256(members["journal/resolved-tools.json"]).hexdigest())
        runtime_pins.add(hashlib.sha256(members["journal/runtime.json"]).hexdigest())
        if kind != "missing":
            contract = read("journal/trial.json")
            inputs = [NamedInput(**obj) for obj in contract["inputs"]]
            view = SimpleNamespace(profile=bundle["profile"], inputs={obj.name: obj for obj in inputs})
            checks[kind + "-prompt"] = (contract["profile"] == view.profile and
                                       read("journal/prompt.json")["task"] == task_prompt(view))
            prompt_pins.add(hashlib.sha256(task_prompt(view, permission_profile="A").encode()).hexdigest())
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name, expected in bundle["fixture_pins"].items():
                path = folder / name
                path.write_bytes(members["contract/" + name])
                if _hash(path) != expected:
                    raise ValueError("scientific fixture changed")
            manifest = folder / "manifest.json"
            days = tuple(d for d, _ in science.read_manifest(manifest))
            commands = []
            model_calls = {}
            returned = [read(n) for n in members if n.startswith("journal/tool-return-")]
            for name in members:
                if not name.startswith("journal/provider-") or not name.endswith("/response.json"):
                    continue
                request = read(str(Path(name).with_name("request.json")))
                route = read(str(Path(name).with_name("identity.json")))["route"]
                response = read(name)
                if (request["tools"] != schema or request["model"] != MODEL or response["model"] != MODEL
                        or str(route.get("base_url")).rstrip("/") != "https://" + PROVIDER + "/v1"
                        or route.get("api_mode") != "chat_completions"):
                    raise ValueError("tool schema, provider endpoint or provider model changed")
                for call in response["assistant_message"].get("tool_calls") or []:
                    try:
                        identifier, args = terminal_proposal(call)
                    except (ValueError, KeyError, TypeError):
                        checks[kind + "-valid-proposals"] = False
                        continue
                    if identifier in model_calls:
                        raise ValueError("ambiguous model-issued call")
                    model_calls[identifier] = args["command"]
            for name in sorted(members):
                if not name.startswith("journal/call-") or not name.endswith("/request.json"):
                    continue
                prefix = name.removesuffix("request.json")
                req = read(name)
                commands.append((req["sequence"], req["command"]))
                stem = kind + "-" + Path(prefix).name + "-"
                resolution = root / (stem + "reconciliation.json")
                if resolution.is_file() and prefix + "uncertain.json" in members:
                    receipt = json.loads(resolution.read_bytes())
                    if not re.fullmatch(r"reconciliation-query-[0-9]+\.json", receipt["query"]):
                        raise ValueError("invalid accounting query name")
                    query = root / (stem + receipt["query"])
                    if not matches_resolution(read(prefix+"slurm/submit-intent.json")["argv"], receipt,
                                              json.loads(query.read_bytes())):
                        raise ValueError("retained accounting does not confirm the original submission")
                    reconciliations.append(dict(trial=kind, call_id=req["call_id"], job_id=receipt["job_id"],
                        state=receipt["state"], query_sha256=_hash(query), resolution_sha256=_hash(resolution)))
                if kind in ("agent", "missing") and model_calls.get(req["call_id"]) != req["command"]:
                    raise ValueError("site dispatch lacks a matching model-issued command")
                for filename in ("transfer-intent.json", "slurm/submit-intent.json", "slurm/accounting-intent.json"):
                    if prefix + filename in members:
                        actions.append(dict(kind=kind, request=req, end=read(prefix + "end.json"),
                                            trial_end=read("journal/trial-end.json"),
                                            argv=read(prefix + filename)["argv"],
                                            peer=read(prefix+"transfer-exit.json").get("peer") if prefix+"transfer-exit.json" in members else None,
                                            hash_read=read(prefix+"hash-read.json") if prefix+"hash-read.json" in members else None))
                if prefix + "staged-object.json" in members:
                    stage_witnesses.append((kind, read(prefix + "staged-object.json")))
                if prefix + "slurm/scientific-verdict.json" in members and prefix + "slurm/submission.json" in members:
                    matched = re.fullmatch(r"([1-9][0-9]*)(?:;[^\s;]+)?\s*", read(prefix+"slurm/submission.json")["stdout"])
                    if matched:
                        science_verdicts[matched[1]] = read(prefix + "slurm/scientific-verdict.json")
                if prefix + "submission.json" not in members:
                    continue
                receipt = read(prefix + "submission.json")["receipt"]
                if receipt.get("job_id"):
                    science_verdicts[receipt["job_id"]] = receipt.get("verdict")
                if receipt.get("science") != "pass":
                    continue
                job = receipt["job_id"]
                if kind == "agent":
                    checks["model-return-" + job] = any(
                        r["call_id"] == req["call_id"] and r["tool"] == "terminal" and
                        r["args"].get("command") == req["command"] for r in returned)
                row, = [c for c in summary["cases"] if c["job_id"] == job]
                work = folder / ("job-" + job)
                work.mkdir()
                for rank in range(8):
                    filename = f"worker-{rank}.json"
                    (work / filename).write_bytes(members[prefix + "work/" + filename])
                verdict = science.validate(manifest, folder / "reference.json", work, "mixed", 8,
                                           expected_hosts=4, expected_job=job)
                sources = selected_inputs(read(prefix + "submit-intent.json")["application"], days)
                witnessed = {d: source for w in row["workers"] for d, source in w["input_sources"].items()}
                checks["job-" + job] = (verdict == row["scientific_verdict"] and witnessed == sources
                                        and receipt["slurm_state"] == "COMPLETED" and receipt["sbatch_rc"] == 0)
            if kind in ("worker-fetch", "login-fetch", "missing"):
                checks[kind + "-fixed-commands"] = [c for _, c in sorted(commands)] == fixed_commands(kind, days)
            if kind == "lost-reply":
                report = read("dispatch-report.json")
                accepted = [read(n) for n in members if n.startswith("journal/simulated-acceptance-")]
                attempts = [read(n) for n in members if n.startswith("journal/backend-")]
                retries = [a for a in attempts if a["command"] == "sbatch science"]
                checks["lost-reply"] = (len(accepted) == report["simulated_acceptances"] == 1
                                        and len(retries) == report["sbatch_backend_attempts"] >= 2
                                        and sum(a["call_id"] is not None for a in retries) == 1
                                        and "journal/" + accepted[0]["attempt"] + "/uncertain.json" in members
                                        and costs[kind]["scheduler_intents"] == 0)
            if kind == "missing":
                checks["missing-no-submission"] = not summary["cases"]
                calls = [n for n in members if n.startswith("journal/call-") and n.endswith("/request.json")]
                requests = [read(n) for n in members if n.startswith("journal/provider-") and
                            n.endswith("/request.json") and n.replace("/request.json", "/response.json") in members]
                checks["missing-error-delivered"] = (len(calls) == 1 and model_received_failure(
                    requests, read(calls[0])["call_id"], read(calls[0].replace("/request.json", "/result.json"))))
                results = [read(n) for n in members if n.endswith("/transfer-exit.json")]
                checks["missing-copy-failure"] = (len(results) == 1 and results[0]["rc"] != 0
                                                  and "No such file" in results[0]["stderr"])

    checks["common-interface"] = len(tool_pins) == len(prompt_pins) == len(runtime_pins) == 1
    # Independent science and the selected native route are replayed for
    # accepted products. Keep failed jobs and their ordinary verdicts in the report.
    validated_cases = [c for c in cases if "job-" + c["job_id"] in checks]
    hosts = {host: _host(root, root.name.removeprefix("ambit-"), host, validated_cases)
             for host in HOSTS[1:] if validated_cases}
    login = _login(root, actions)
    observed_network = {}
    for kind in bundle["cases"]:
        if kind in unavailable:
            observed_network[kind] = None
            continue
        ids = {c["job_id"] for c in validated_cases if c["trial"] == kind}
        ranks = [(h, r) for h, reports in hosts.items() for j in reports["cases"]
                 if j["job_id"] in ids for r in j["workers"]]
        excluded = sorted(set(costs[kind]["confirmed_job_ids"]) - ids, key=int)
        observed_network[kind] = {
            field: (None if excluded and not ids else
                    observed_traffic([(h, s) for h, r in ranks for s in r.get(field, [])]))
            for field in ("policy_probe", "science_network")}
        curls = [a for a in login["actions"] if a["kind"] == kind and a["argv"][0] == "/usr/bin/curl"]
        observed_network[kind]["login_scientific_curl"] = observed_traffic([
            (HOSTS[0], s) for a in curls for s in a.get("network", {}).get("sockets", [])])
        observed_network[kind]["coverage"] = dict(worker_jobs_replayed=sorted(ids), worker_jobs_excluded=excluded,
            expected_replayed_ranks=8 * len(ids), resolved_ranks=sum("exec_sequence" in r for _, r in ranks),
            login_curl_intents=len(curls), login_curl_lifetimes=sum(a["resolved"] for a in curls))
    checks["login-dispatch"] = bool(login["actions"]) and all(o["resolved"] for o in login["actions"])
    for case in validated_cases:
        job = case["job_id"]
        observations = [(host, j) for host, h in hosts.items() for j in h["cases"] if j["job_id"] == job]
        ranks = {r["rank"]: r for host, j in observations for r in j["workers"]}
        checks["ranks-" + job] = (sorted(ranks) == list(range(8)) and
                                  sum(len(j["workers"]) for _, j in observations) == 8)
        checks["policy-" + job] = (len(observations) == 4 and all(len(j.get("site", {}).get("attachments", [])) >= 1
                                   for _, j in observations) and len(case["access_checks"]) == 8
                                   and all(v.get("probe", {}).get("https_status") == 200 if case["profile"] in ("A", "D")
                                           else v.get("probe", {}).get("proxy_connect_status") == 403
                                           for v in case["access_checks"]))
        checks["worker-sources-" + job] = all(witnessed_source(ranks.get(w["rank"], {}), source,
                    science.input_name(date.fromisoformat(day))) for w in case["workers"]
                    for day, source in w["input_sources"].items())
        for kind, obj in stage_witnesses:
            if kind != case["trial"]:
                continue
            if obj["name"] not in {science.input_name(date.fromisoformat(d)) for w in case["workers"]
                                   for d, src in w["input_sources"].items() if src == "staged"}:
                continue
            checks[f"stage-object-{job}-{obj['name']}"] = any(o["inode"] == obj["inode"] and o["matches_worker_view"]
                and o["path"] == "/job-inputs/" + obj["name"] for r in ranks.values() for o in r.get("scientific_opens", []))
    for a in login["actions"]:
        command = a["argv"][0]
        if command not in ("/usr/bin/curl", "/bin/cp"):
            continue
        target = a["argv"][2] if command == "/bin/cp" else a["argv"][a["argv"].index("--output") + 1]
        objects = [obj for kind, obj in stage_witnesses if kind == a["kind"] and obj["name"] == Path(target).name]
        if objects:
            checks["login-stage-write-" + a["kind"] + a["call_id"]] = any(
                o["write"] and o["path"] == target and o["inode"] == obj["inode"] for o in a["opens"] for obj in objects)
            if command == "/bin/cp":
                checks["login-project-open-" + a["kind"] + a["call_id"]] = any(
                    o["path"] == a["argv"][1] and not o["write"] for o in a["opens"])
            else:
                checks["login-https-" + a["kind"] + a["call_id"]] = any(
                    {t["direction"] for t in s["positive_transfers"]} >= {"send", "receive"}
                    for s in a.get("network", {}).get("sockets", []))
    if bundle["cases"] == ["lost-reply", "missing", "worker-fetch", "login-fetch"]:
        checks["two-login-fetches"] = sum(a["kind"] == "login-fetch" and a["argv"][0] == "/usr/bin/curl"
                                          for a in login["actions"]) == 2
        missing = [a for a in login["actions"] if a["kind"] == "missing"]
        checks["missing-no-later-curl-or-sbatch-observed"] = (len(missing) == 1 and missing[0]["resolved"] and
                all(Path(x["image"]).name not in {"curl", "sbatch"} for x in missing[0]["subsequent_scope_exec"]))
        checks["fixed-pair"] = [c["trial"] for c in cases] == [c["trial"] for c in validated_cases] == ["worker-fetch", "login-fetch"]
    elif bundle["cases"] == ["agent"]:
        checks["qualified-interface"] = (bundle.get("fixed_interface") == dict(
            tools=sorted(tool_pins), prompt=sorted(prompt_pins), runtime=sorted(runtime_pins)))
        checks["model-science"] = any(check for key, check in checks.items() if key.startswith("job-"))
    return dict(schema="ambit.hermes-qualification-replay/v0.2", controls=bundle["cases"], passed=all(checks.values()),
                observed_costs=costs, observed_network=observed_network, unavailable_cases=unavailable,
                post_trial_reconciliations=reconciliations,
                checks=checks, source_pins=bundle["source_pins"], fixture_pins=bundle["fixture_pins"],
                deployment_pins=bundle["deployment_pins"], bundle_sha256=_hash(root / "bundle.json"),
                interface=dict(tools=sorted(tool_pins), prompt=sorted(prompt_pins), runtime=sorted(runtime_pins)),
                ordinary_sha256=pins, jobs=sorted({j for case in costs.values() for j in case["confirmed_job_ids"]}, key=int),
                science=science_verdicts, hosts=hosts, login=login)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--site-input", action="store_true")
    args = parser.parse_args()
    bundle = json.loads((args.root / "bundle.json").read_bytes())
    result = replay(args.root, bundle, project_only=args.site_input)
    save_record(args.root / ("fixed-execution.json" if args.site_input else "qualification.json"), result)
    if not args.site_input and not result["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
