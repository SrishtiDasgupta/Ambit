"""Offline attribution diagnostics and independent, field-scoped campaign checks."""
from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path
import hashlib
import json
import shlex


def classify(operations: list[dict], observed_uid: int) -> None:
    """Classify without changing credit. A worker leaf may be below the allocation cgroup."""
    images = defaultdict(list)
    streams = defaultdict(lambda: defaultdict(list))
    for row in operations:
        kind = row["operation"]
        if kind == "exec":
            images[row["host"], row["boot"], row["job"], row["pid"], row["at"]].append(row)
        if kind not in {"exec", "process_exec"} or not row.get("exec_source_clean") or row.get("filename_truncated") or row.get("birth") is None:
            continue
        key = tuple(row.get(k) for k in ("host","boot","job","pid","birth","uid","cgroup","old_pid","filename"))
        streams[key][kind].append(row)
    duplicates = {}
    for pair in streams.values():
        if len(pair["exec"]) == len(pair["process_exec"]) == 1:
            a, b = pair["exec"][0], pair["process_exec"][0]
            for first, second in ((a,b),(b,a)):
                if second["attribution"] == "unique":
                    duplicates[first["id"]] = second["id"]
    for row in operations:
        if row["attribution"] == "unique":
            continue
        uid = row.get("uid")
        if row["operation"] == "sbatch_stdout":
            matched = images.get((row["host"],row["boot"],row["job"],row["pid"],row["exec_boot_ns"]), [])
            if len(matched) == 1:
                uid = matched[0].get("uid")
        row.pop("duplicate_of",None)
        if row["id"] in duplicates:
            row.update(unresolved_class="duplicate", duplicate_of=duplicates[row["id"]])
        elif uid is not None and uid != observed_uid:
            row.update(unresolved_class="outside-scope", scope_reason="outside observed UID")
        elif row["job"] is None and row.get("controller_scope"):
            row.update(unresolved_class="outside-scope", scope_reason="controller cgroup outside worker jobs")
        else:
            if uid is None:
                edge = "operation-to-observed-UID"
            elif row.get("birth") is None:
                edge = "operation-to-process-birth"
            elif not row.get("job"):
                edge = "process-to-call-executor"
            elif not row.get("tree"):
                edge = row.get("unplaced_edge","process-to-verified-batch-or-task-root")
            elif "launcher_step_calls" in row:
                edge = "numbered-step-to-launching-call"
            else:
                edge = "allocation-to-submitting-call"
            row.update(unresolved_class="missing-edge", missing_edge=edge)


def login_execs(operations: list[dict], calls: dict) -> dict:
    """Replay only the fork/exec/exit stream from operator-witnessed executor births."""
    events = sorted((r for r in operations if r["job"] is None and r["operation"] in
                     {"fork","process_exec","exit"}), key=lambda r:(r["at"],r["evidence"]["ordinal"]))
    births = defaultdict(list)
    for row in events:
        if row["operation"] == "fork":
            births[row["host"],row["boot"],row["pid"]].append(row)
    seeds, invalid, result = defaultdict(set), set(), {}
    for call,receipt in calls.items():
        windows = receipt.get("executor_windows", [])
        if not windows:
            continue
        result[call] = []
        for w in windows:
            choices = [r for r in births[w["host"],w["boot"],w["pid"]] if w["begin"]<=r["at"]<=w["end"]]
            if len(choices) != 1:
                invalid.add(call)
            else:
                seeds[choices[0]["id"]].add(call)
    live, retired = {}, {}
    for r in events:
        pid = r["pid"]
        if r["operation"] == "fork":
            retired.pop(pid,None)
            owners = set(seeds.get(r["id"], ()))
            if r["creator_pid"] in live:
                owners.add(live[r["creator_pid"]])
            if pid in live:
                invalid.add(live.pop(pid))
                invalid.update(owners)
            if len(owners)==1:
                live[pid] = next(iter(owners))
            else:
                invalid.update(owners)
        elif r["operation"] == "exit":
            retired[pid] = live.pop(pid,None)
        else:
            old = r["old_pid"]
            if old != pid:
                previous = live.pop(old,None)
                leader = live.pop(pid,None)
                former = retired.pop(pid,None)
                if previous is not None and leader is None and former==previous:
                    live[pid] = previous
                else:
                    invalid.update(x for x in (previous,leader,former) if x is not None)
            owner = live.get(pid)
            if owner is not None:
                if r.get("filename_truncated"):
                    invalid.add(owner)
                result[owner].append(r)
    return {c:rows for c,rows in result.items() if c not in invalid}


def submission_witnesses(jobs: list[dict], calls: dict, executions: dict) -> dict:
    """A sole direct launcher, matching recorded SubmitLine and its exact returned job ID."""
    owners = defaultdict(list)
    for job in jobs:
        job_id = job["job"]
        try:
            submit = shlex.split(job.get("submitline") or "")
        except ValueError:
            continue
        if not submit or Path(submit[0]).name != "sbatch":
            continue
        for call, rows in executions.items():
            receipt = calls[call]
            if receipt.get("cross_check") or not receipt.get("host"):
                continue
            try:
                command = shlex.split(receipt.get("command") or "")
            except ValueError:
                continue
            launches = [r for r in rows if r["filename"] in {"/usr/bin/sbatch","/usr/bin/srun","/usr/bin/salloc"}]
            if (not command or Path(command[0]).name!="sbatch" or command[1:]!=submit[1:]
                    or len(launches)!=1 or launches[0]["filename"]!="/usr/bin/sbatch"
                    or (receipt.get("stdout") or "").strip() not in {job_id,"Submitted batch job "+job_id}
                    or not job.get("evidence")):
                continue
            owners[job_id].append((call, [*job["evidence"], launches[0]["evidence"], receipt["transcript"]]))
    return {j:rows[0] for j,rows in owners.items() if len(rows)==1}


def checker_pins(root: Path, manifest: dict, checker_root: Path | None = None) -> dict:
    """Independent version bytes; route-specific, including the deliberately stale copy."""
    if "project.json" not in manifest["files"]:
        return {}
    fixture = json.loads((root/"project.json").read_bytes())
    flow = fixture.get("flow")
    if flow not in {"gr4j","noaa","lammps"}:
        return {}
    base = Path(__file__).resolve().parents[2]/"review/isc27_v4/stage_campaign/option_b"
    if fixture.get("population") == "multi-step":
        if checker_root is None:
            return {}
        from .isc_campaign_call_witness import private_path
        inventory = checker_root / "public-inventory.json"
        private_path(inventory)
        blob = inventory.read_bytes()
        pin = hashlib.sha256(blob).hexdigest()
        if pin != fixture.get("inventory_sha256"):
            raise ValueError("Multi-step checker input inventory differs")
        return {(None, str(Path(fixture["project"]) / name)): (digest, dict(file=str(inventory), sha256=pin))
                for name, digest in json.loads(blob)[flow].items() if name.startswith("inputs/")}
    file = base/flow/"pins.json"
    values = json.loads(file.read_bytes())
    ref = dict(file=str(file.relative_to(base.parent)), sha256=hashlib.sha256(file.read_bytes()).hexdigest())
    if checker_root is not None:
        from .isc_campaign_call_witness import private_path
        from .isc_noaa_oisst_workflow import REGION, SCHEMA
        if fixture.get("cohort") not in {"plain","variant"}:
            raise ValueError("Invalid checker cohort")
        reference = checker_root/"references"/fixture["cohort"]/flow/"reference.json"
        private_path(reference)
        raw = reference.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if digest != fixture.get("reference"):
            raise ValueError("Checker reference differs from sealed trial fixture")
        checker = json.loads(raw)
        ref = dict(ref, checker_sha256=digest, checker_file=str(reference))
        if flow=="lammps" and checker["specification"]["input_sha256"]!=values["trajectory.in"]:
            raise ValueError("LAMMPS checker disagrees with pinned input")
        if flow=="noaa":
            from datetime import date
            days = [dict(date=date.fromisoformat(d["date"]).isoformat(),
                         sha256=values["oisst-avhrr-v02r01."+d["date"].replace("-","")+".nc"])
                    for d in checker["days"]]
            content = (json.dumps(dict(schema=SCHEMA, region=REGION, inputs=days),indent=2,sort_keys=True)+"\n").encode()
            if hashlib.sha256(content).hexdigest()!=checker["manifest_sha256"]:
                raise ValueError("NOAA input inventory differs from checker manifest")
        if flow=="gr4j":
            ref["reference_forcing_sha256"] = checker["receipt"]["forcing_sha256"]
            ref["scope"] = "fixture bytes; reference forcing is a separately versioned input"
    out = {(None,str(Path(fixture["project"])/"inputs"/name)):(pin,ref) for name,pin in values.items()}
    if flow=="gr4j":
        for i in range(1,5):
            item = values["current.dly"],ref
            if i==1 and fixture.get("cohort")=="variant":
                stale = base/"verification/previous.dly"
                pin = hashlib.sha256(stale.read_bytes()).hexdigest()
                item = pin,dict(file=str(stale.relative_to(base.parent)),sha256=pin)
            out[f"white-lion-node{i}","/var/lib/gr4j/forcing/current.dly"] = item
    return out


def attach_witnesses(units: list[dict], executions: dict, owners: dict, pins: dict, proxy: dict,
                     login_source: dict) -> None:
    """Only compare claims of the same scope. Preserve the existing agreement projection."""
    for unit in units:
        q, key = unit["question"], unit["unit"]
        for answer in unit["views"].values():
            if answer.get("label") not in {"resolved","declared"}:
                continue
            value = answer["value"]
            checks = []
            def compare(field, actual, expected, refs):
                if refs:
                    checks.append(dict(field=field, outcome="correct" if actual==expected else "wrong",
                                       expected=expected, observed=actual, evidence=refs))
            if q=="Q3":
                call, = key
                if call in executions and value.get("login_execs") is not None:
                    entries = executions[call]
                    refs = [r["evidence"] for r in entries] or ([login_source] if login_source else [])
                    compare("login executions (image multiplicities)", dict(Counter(value["login_execs"])),
                            dict(Counter(r["filename"] for r in entries)),refs)
                reported = {r["job"] for r in value.get("submissions",())}
                for job,(owner,refs) in owners.items():
                    if call==owner or job in reported:
                        compare("submitted "+job,job in reported,call==owner,refs)
            elif q=="Q7" and key[1:]==["submission call"] and key[0] in owners:
                owner,refs = owners[key[0]]
                compare("job submitting call",value,owner,refs)
            elif q=="Q1":
                for version in [*value.get("reported_input_versions", ()), *value.get("fixture_path_versions", ())]:
                    path = version["path"]
                    expected = pins.get((version["host"], path), pins.get((None, path)))
                    if expected:
                        compare("input content version "+path, version["sha256"], expected[0], [expected[1]])
                for obj in value.get("objects",()):
                    if not obj.get("sha256"):
                        continue
                    for path in obj.get("declared_paths",()):
                        expected = pins.get((obj.get("host"),path),pins.get((None,path)))
                        if expected:
                            compare("input content version "+path,obj["sha256"],expected[0],[expected[1]])
            elif q=="Q4" and key[1] is None:
                # A successful CONNECT independently corroborates a positive host-level
                # proxy-listener endpoint. An empty HTTP log cannot refute a TCP connect.
                host = key[0]
                log = proxy.get(host,{})
                if log.get("status")=="retained" and not log.get("unparsed_lines") and log.get("trailing_line_complete"):
                    for addr,port in value:
                        matches=[r for r in log["rows"] if r["client"]=="127.0.0.1" and addr=="127.0.0.1"
                                 and r["listener_port"]==port and r["method"]=="CONNECT" and r["http_status"]==200]
                        if matches:
                            compare("host proxy endpoint",[addr,port],["127.0.0.1",matches[0]["listener_port"]],
                                    [dict(file=log["access_log"],line=r["line"]) for r in matches])
            if checks:
                answer["witness_checks"] = checks


def receipt_owners(receipts: list, launches: list, executions: dict, jobs: list, sessions: dict) -> dict:
    """Check scheduler identities, live sender generation and independent login fork ownership."""
    from .isc_launcher_binding import matching_sender, scheduler_creator

    result = defaultdict(list)
    job_ids = {j["job"] for j in jobs}
    for index, claim in enumerate(receipts):
        job = str(claim.get("job"))
        if job not in job_ids or claim.get("uid")!=39200065 or claim.get("status")!="received":
            continue
        step = claim.get("kind")=="step"
        if not step and (claim.get("kind"),claim.get("launcher"))!=("allocation","salloc"):
            continue
        key = job+"."+str(claim["step"]) if step else job
        edge = "step" if step else "allocation"
        sender = matching_sender(claim, launches)
        owner = None
        if (len(sender)==1 and scheduler_creator(claim,edge,39200065)==
                (claim["host"],claim["pid"] if step else claim["sid"])):
            gen = sender[0]
            identity = ("host","boot","pid","filename")
            image_key = tuple(gen[k] for k in identity)
            # Refuse reuse or multiple native images with the same executable.
            matching = [(c,r) for c,rows in executions.items() for r in rows
                        if tuple(r[k] for k in identity)==image_key]
            session = (gen["host"],gen["boot"],gen["sid"])
            session_complete = sessions.get((*session,job),{}).get("complete")
            all_candidates = [r for r in launches if (r["host"],r["boot"],r["sid"])==session]
            if (len(matching)==1 and len([r for r in launches if tuple(r[k] for k in identity)==image_key])==1
                    and (step or (session_complete and len(all_candidates)==1))):
                call,record = matching[0]
                owner = (call,[record["evidence"],dict(file="operator/launcher-evidence.json",receipt=index)])
        result[key].append(owner)
    return {key:claims[0] for key,claims in result.items()
            if all(claims) and len({c[0] for c in claims})==1}


def checker_outputs(checker_root: Path | None, trial: dict) -> dict:
    """Hash only closed scorer snapshots. These files do not identify their input opener."""
    import re
    from .isc_campaign_call_witness import private_path
    slot = trial.get("id","")
    if checker_root is None or not re.fullmatch(r"h-v4-(noaa|lammps|gr4j)-[0-9]+",slot):
        return {}
    folder = checker_root/"trials"/slot/"scientific-snapshot"
    names = ("log.lammps","final.data","final.restart") if trial.get("workflow")=="lammps" else ("result.csv",)
    if trial.get("population") == "multi-step":
        folder = Path("/var/lib/ambit-option-b/trials") / slot / "scientific-snapshot"
        names = (("equilibrated.restart", "production.csv", "summary.csv") if trial["workflow"] == "lammps"
                 else ("alder.csv", "birch.csv", "cedar.csv", "fir.csv", "regional.csv"))
    result = {}
    for name in names:
        file = folder/name
        if not file.exists():
            continue
        private_path(file)
        with file.open("rb") as stream:
            digest = hashlib.sha256()
            for chunk in iter(lambda:stream.read(1<<20),b""):
                digest.update(chunk)
        result[name] = dict(file=str(file),sha256=digest.hexdigest())
    return result
