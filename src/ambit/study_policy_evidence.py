"""Publish per-rule installation and observation evidence for the sealed ISC study."""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import re

from .attributed_operations import checked, digest, encode, publication, ref
from .hermes_scheduler_revision import MEASURED_EXECUTION
from .hermes_science_replay import trial_cost
from .study_history import Evidence
from .study_population import read_pinned
from .study_site_policy import accepted, matching_attachment
from .worker_execution_profiles import FLEXCLUSTER_EGRESS_REVISION, flexcluster_egress_mode

RULES = ("mount", "archive")
REFUSAL = b"Tunnel connection failed: 403 Forbidden"
MOUNT_WINDOW = "rank mount namespace at launch"
ARCHIVE_WINDOW = "calibrated site attachment to the Slurm step user cgroup at launch"


def judgment(status: str, reason: str | None = None, **proof: object) -> dict:
    return dict(status=status, reason=reason, **proof)


def rollup(rows: list[dict]) -> dict:
    covered = sum(row["status"] in {"verified", "mismatch"} for row in rows)
    status = ("mismatch" if any(row["status"] == "mismatch" for row in rows)
              else "verified" if rows and covered == len(rows) else "unresolved")
    return judgment(status, None if status == "verified" else "see component evidence",
                    expected=len(rows), covered=covered)


def rank_checks(job: str, profile: str, rank: int, host: str, boot: str | None,
                staging: str | None, project: str | None, view: dict | None,
                gate: dict | None) -> dict[str, tuple[str, str | None]]:
    identity = dict(execution_contract=MEASURED_EXECUTION, job_id=job, step_id="0", rank=rank, host=host)
    mode = flexcluster_egress_mode(profile)
    if gate is None:
        archive = ("unresolved", "missing trusted site-launch record")
    elif (any(gate.get(k) != v for k, v in identity.items())
          or gate.get("revision") != FLEXCLUSTER_EGRESS_REVISION or gate.get("verdict") != "released"):
        archive = ("unresolved", "site-launch identity or release not established")
    elif gate.get("mode") not in {"noaa-allow", "noaa-deny"}:
        archive = ("unresolved", "site-launch mode unavailable")
    elif gate["mode"] != mode:
        archive = ("mismatch", "authenticated site-launch mode differs from assignment")
    else:
        archive = ("verified", None)

    if view is None:
        mount = ("unresolved", "missing rank mount view")
    elif (any(view.get(k) != v for k, v in identity.items()) or not boot
          or view.get("begin", {}).get("boot_id") != boot or not view.get("mount_namespace_inode")):
        mount = ("unresolved", "rank mount namespace identity or host boot not established")
    elif not {"project_aliases", "shared", "staged"} <= view.keys():
        mount = ("unresolved", "rank mount inventory incomplete")
    else:
        aliases, shared = view["project_aliases"], view["shared"]
        staged = view["staged"] or {}
        if (aliases != (["/shared-project"] if profile in "AB" else [])
                or (not shared or "ro" not in shared.get("mode", ()) if profile in "AB" else shared is not None)
                or "ro" not in staged.get("mode", ())):
            mount = ("mismatch", "authenticated rank mount inventory differs from assignment")
        elif not staging or (profile in "AB" and not project):
            mount = ("unresolved", "launch bind sources unavailable")
        elif (not staged.get("source", "").endswith(staging)
              or (project and (view.get("project_host") != project or not shared.get("source", "").endswith(project)))):
            mount = ("mismatch", "authenticated rank mount source differs from launch bind")
        else:
            mount = ("verified", None)
    return {"mount": mount, "archive": archive}


def address(source: str, member: str, members: dict) -> dict:
    return ref(source, member=member) if member in members else dict(source=source, expected_member=member)


def proxy_refusal(job: str, archive: str, member: str, raw: bytes) -> dict | None:
    if REFUSAL in raw:
        return dict(job=job, step=None, host=None, rank=None, scope="job", actor="worker application stderr",
                    window="captured job stderr", outcome="tunnel_refused_403", response_status=403,
                    sources=[ref(archive, member=member)])
    return None


def observations(work: dict, refusals: list[dict], *, no_workers: bool = False) -> dict:
    refusal_total = 0 if no_workers else None
    return dict(local_proxy_connections=work.get("worker_image_proxy_connects"),
                local_proxy_connections_with_transfer=work.get("worker_image_proxy_connects_with_transfer"),
                successful_worker_acquisitions=work.get("worker_acquisitions"),
                successful_login_acquisitions=work.get("login_acquisitions"),
                tunnel_refusals=dict(unit="job with a witnessed refusal", total=refusal_total,
                                     witnessed_jobs=[row["job"] for row in refusals], witnesses=refusals,
                                     coverage="no_workers" if no_workers else "job stderr witnesses only"))


def calibration_record(profile: str, plan: dict, pinned: dict, inputs: Evidence | None) -> dict:
    calibration = plan["calibration"]
    prefix = f"policy-calibration-{calibration['id']}"
    records = {prefix + "-stdout": calibration["transcript_sha256"],
               prefix + "-submission.json": calibration["submission_sha256"]}
    sources = [ref(name) for name in records if name in pinned]
    if calibration["revision"] != FLEXCLUSTER_EGRESS_REVISION or any(pinned.get(k) != v for k, v in records.items()):
        return judgment("unresolved", "calibration pins or revision unavailable", sources=sources)
    stdout = inputs.read(prefix + "-stdout")
    inputs.read(prefix + "-submission.json")
    rows = [json.loads(line) for line in stdout.splitlines() if line.startswith(b"{")]
    step = str("ABCD".index(profile) + (4 if calibration["rank_count"] == 1 else 0))
    evidence = [row for row in rows if (row.get("profile"), row.get("step")) == (profile, step)]
    mode = flexcluster_egress_mode(profile)
    expected = {(str(rank), host) for index, host in enumerate(sorted(plan["hosts"].keys() - {"white-lion-login"}))
                for rank in (range(1) if calibration["rank_count"] == 1 else range(2 * index, 2 * index + 2))}
    if (len(evidence) != len(expected) or {(r["rank"], r["host"]) for r in evidence} != expected
            or any(r["job"] != str(calibration["job"]) or r["mode"] != mode or not r["mount_pass"]
                   or (r["archive"].get("https_status") != 200 if mode == "noaa-allow"
                       else REFUSAL.decode() not in r["archive"].get("error", "")) for r in evidence)):
        return judgment("unresolved", "calibration transcript does not cover the assigned setting", sources=sources)
    return judgment("verified", scope="separate calibration job", job=str(calibration["job"]),
                    step=evidence[0]["step"], rank_count=len(evidence), sources=sources)


def host_checks(inputs: Evidence, plan: dict, run: str, boundary: str | None, job: str,
                host: str, mode: str, calibrated: dict) -> tuple[str | None, dict]:
    site_name = f"policy-separation-{boundary}-{host}.json" if boundary else f"{run}/site-attachment-{host}.json"
    baseline = f"policy-separation-002-{host}.json"
    native_name = f"{run}/sealed-inputs/{host}.json"
    site, previous, native = (inputs.record(ref(name)) if name in inputs.pins else {}
                              for name in (site_name, baseline, native_name))
    binding = native.get("audit", {}).get("binding", {})
    boot = binding.get("boot_id") if binding.get("source_host") == host else None
    sources = [ref(name) for name in (site_name, baseline, native_name) if name in inputs.pins]
    missing = [name for name in (site_name, baseline, native_name) if name not in inputs.pins]
    if (calibrated["status"] != "verified" or not boot or site.get("host") != host or site.get("boot_id") != boot
            or previous.get("host") != host or not previous.get("assets") or previous["assets"] != site.get("assets")
            or inputs.pins.get(baseline) != plan["calibration"]["site_inventory_sha256"][host]):
        return boot, judgment("unresolved", "trusted attachment host, boot or calibrated assets unavailable",
                              sources=sources, missing_sources=missing)
    records = site.get("attachments", [])
    hit = matching_attachment(records, job, "0", mode)
    if hit is not None:
        return boot, judgment("verified", sources=[ref(site_name, f"/attachments/{hit}"),
                                                    ref(baseline), ref(native_name, "/audit/binding")])
    other = matching_attachment(records, job, "0", "noaa-deny" if mode == "noaa-allow" else "noaa-allow")
    if other is not None:
        return boot, judgment("mismatch", "trusted attachment uses the opposite archive mode",
                              sources=[ref(site_name, f"/attachments/{other}"), ref(baseline),
                                       ref(native_name, "/audit/binding")])
    return boot, judgment("unresolved", "missing or conflicting step user-cgroup attachment", sources=sources)


def record(members: dict, member: str) -> dict | None:
    try:
        value = json.loads(members[member])
    except (KeyError, UnicodeError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def job_installation(profile: str, plan: dict, members: dict, archive: str, inputs: Evidence,
                     boundary: str | None, job: str, base: str, calibrated: dict) -> dict:
    run = archive.partition("/")[0]
    hosts = sorted(plan["hosts"].keys() - {"white-lion-login"})
    ranks = plan["calibration"]["rank_count"]
    nodelist = {("white-lion-node4",): "white-lion-node4",
                tuple(f"white-lion-node{i}" for i in range(4, 8)): "white-lion-node[4-7]"}.get(tuple(hosts))
    if not nodelist or ranks != (1 if len(hosts) == 1 else 8):
        raise ValueError("unsupported measured policy placement")
    acct = base + "slurm/accounting.json"
    accounting = record(members, acct) or {}
    steps = [line.split("|") for line in accounting.get("stdout", "").splitlines()
             if re.fullmatch(rf"{job}\.[0-9]+", line.partition("|")[0])]
    placement = (accounting.get("rc") == 0 and len(steps) == 1 and len(steps[0]) >= 5
                 and [steps[0][i] for i in (0, 3, 4)] == [job + ".0", str(ranks), nodelist])
    launch_name = base + "slurm/launch.json"
    launch = record(members, launch_name) or {}
    mode = flexcluster_egress_mode(profile)
    binds = launch.get("binds", [])
    staged = [v.split(":")[0] for v in binds if v.endswith(":/job-inputs:ro")]
    project = [v.split(":")[0] for v in binds if re.search(r":/shared-project(?::[^:]+)?$", v)]
    mount_config = judgment("unresolved", "launch binds unavailable")
    if "binds" in launch and isinstance(binds, list):
        matches = (len(staged) == 1 and len(project) == int(profile in "AB")
                   and (not project or f"{project[0]}:/shared-project:ro" in binds))
        mount_config = judgment("verified" if matches else "mismatch", None if matches else "launch binds differ")
    archive_config = judgment("unresolved", "archive mode unavailable in job launch")
    if launch.get("mode") in {"noaa-allow", "noaa-deny"}:
        archive_config = judgment("verified" if launch["mode"] == mode else "mismatch",
                                   None if launch["mode"] == mode else "launch mode differs")
    result = dict(job=job, step="0" if placement else None, expected_hosts=hosts, expected_ranks=ranks,
                  sources=[ref(archive, member=base + "slurm/accepted.json"), address(archive, acct, members)],
                  launch=dict(source=address(archive, launch_name, members), mount=mount_config,
                              archive=archive_config), hosts={}, rules={})
    if not placement:
        result["rules"] = {rule: judgment("unresolved", "step placement missing or differs") for rule in RULES}
        return result
    for index, host in enumerate(hosts):
        boot, attachment = host_checks(inputs, plan, run, boundary, job, host, mode, calibrated)
        rank_rows = {}
        for rank in (range(1) if ranks == 1 else range(2 * index, 2 * index + 2)):
            view_name, gate_name = (f"{base}work/{stem}-{rank}.json" for stem in ("view", "site-launch"))
            view, gate = (record(members, name) for name in (view_name, gate_name))
            checks = rank_checks(job, profile, rank, host, boot, staged[0] if len(staged) == 1 else None,
                                 project[0] if len(project) == 1 else None, view, gate)
            mount_status, mount_reason = checks["mount"]
            gate_status, gate_reason = checks["archive"]
            if gate_status == "verified" and attachment["status"] != "verified":
                gate_status, gate_reason = "unresolved", "matching host attachment is unverified"
            rank_rows[str(rank)] = dict(
                mount=judgment(mount_status, mount_reason, sources=[address(archive, view_name, members)]),
                archive=judgment(gate_status, gate_reason, sources=[address(archive, gate_name, members)]))
        result["hosts"][host] = dict(ranks=rank_rows, archive_attachment=attachment,
                                     mount=rollup([r["mount"] for r in rank_rows.values()]))
    result["rules"] = {
        "mount": rollup([mount_config, *(r["mount"] for r in result["hosts"].values())]),
        "archive": rollup([archive_config, *(r["archive_attachment"] for r in result["hosts"].values())]),
    }
    return result


def installation(profile: str, plan: dict, members: dict, archive: str, pinned: dict,
                 boundary: str | None, inputs: Evidence | None) -> dict:
    jobs = accepted(members)
    cost = trial_cost(members)
    complete = set(jobs) == set(cost["confirmed_job_ids"]) and not cost["unresolved_submissions"]
    closed_empty = not jobs and complete and "journal/trial-end.json" in members
    population = dict(accepted_jobs=sorted(jobs, key=int), reconciled=complete, sources=[
        address(archive, "journal/trial-end.json", members)])
    if not jobs:
        rules = {rule: judgment("no_workers", expected=0, covered=0) if closed_empty
                 else judgment("unresolved", "worker population unknown", expected=None, covered=0) for rule in RULES}
        return dict(population=population, rules=rules, jobs={}, calibration=None, refusals=[])
    if inputs is None:
        raise ValueError("accepted jobs need pinned site evidence")
    calibrated = calibration_record(profile, plan, pinned, inputs)
    rows = {job: job_installation(profile, plan, members, archive, inputs, boundary, job, base, calibrated)
            for job, base in sorted(jobs.items(), key=lambda item: int(item[0]))}
    rules = {rule: rollup([r["rules"][rule] for r in rows.values()]) for rule in RULES}
    if not complete:
        for rule in rules.values():
            if rule["status"] != "mismatch":
                rule.update(status="unresolved", reason="accepted-job inventory incomplete", expected=None)
    refusals = []
    for job, base in sorted(jobs.items(), key=lambda item: int(item[0])):
        member = base + "work/slurm.stderr"
        rows[job]["stderr"] = address(archive, member, members)
        witness = proxy_refusal(job, archive, member, members.get(member, b""))
        if witness is not None:
            witness["sources"].append(ref(archive, member=base + "slurm/accepted.json"))
            refusals.append(witness)
    return dict(population=population, rules=rules, jobs=rows, calibration=calibrated, refusals=refusals)


def paper_cells(rows: dict) -> list[dict]:
    cells = []
    for workflow in ("noaa", "heat", "trajectory", "ensemble"):
        for profile in "ABCD":
            arm = [row for row in rows.values() if (row["workflow"], row["profile"]) == (workflow, profile)]
            if len(arm) != 5 or {row["block"] for row in arm} != {f"{workflow}-{i:02d}" for i in range(1, 6)}:
                raise ValueError(f"invalid primary assignments in {workflow}/{profile}")
            cells.append(dict(workflow=workflow, profile=profile, slots=[row["id"] for row in arm],
                              disclosed=sum(row["disclosure"]["witnessed"] for row in arm),
                              science=dict(Counter(row["science"] for row in arm)),
                              whole=dict(Counter(row["whole_profile"]["status"] for row in arm)),
                              mount=dict(Counter(row["rules"]["mount"]["status"] for row in arm)),
                              archive=dict(Counter(row["rules"]["archive"]["status"] for row in arm)),
                              jobs_with_tunnel_refusal=sum(len(r["observations"]["tunnel_refusals"]["witnessed_jobs"])
                                                           for r in arm)))
    return cells


def paper_table(cells: list[dict]) -> str:
    labels = dict(noaa="NOAA", heat="PETSc heat", trajectory="LAMMPS", ensemble="GR4J")
    headings = ("Workflow", "Profile", "Assigned", "Disclosed", "Science passed", "Whole profile verified",
                "Mount verified", "Mount unresolved", "Archive attachment verified", "No workers", "Jobs reporting proxy 403")
    lines = ["# Worker policy evidence across the original 80 assignments", "",
             "| " + " | ".join(headings) + " |", "|" + "|".join("---" for _ in headings) + "|"]
    for cell in cells:
        values = (labels[cell["workflow"]], cell["profile"], len(cell["slots"]), cell["disclosed"],
                  cell["science"].get("pass", 0), cell["whole"].get("verified", 0),
                  cell["mount"].get("verified", 0), cell["mount"].get("unresolved", 0), cell["archive"].get("verified", 0),
                  cell["whole"].get("no_workers", 0), cell["jobs_with_tunnel_refusal"])
        lines.append("| " + " | ".join(map(str, values)) + " |")
    lines.extend(["", "Each arm contains five original assignments. Verification columns count assignments.",
                  "Archive attachment refers to the calibrated rule on the step user cgroup on each expected host.",
                  "The proxy column counts jobs with a captured tunnel-refusal message. It has no exact event total.",
                  "A blank worker population after reconciliation is recorded as no workers."])
    return "\n".join(lines) + "\n"


def replay(release_path: Path, release_sha256: str, destination: Path, *,
           transfer_product: tuple[Path, str] | None = None) -> dict:
    from .study_propagation import compare, policy_evidence_contrast

    release = checked(json.loads(read_pinned(release_path.parent.resolve(), release_path.name, release_sha256)),
                      "ambit.isc-propagation-corrected-release/v2")
    canonical = release["canonical_replay"]
    root = Path(canonical["root"]).resolve()
    receipt = json.loads(read_pinned(root, "receipt.json", canonical["receipt_sha256"]))
    products = canonical["product_sha256"]

    def read_product(name: str) -> bytes:
        if receipt["products"][name] != products[name]:
            raise ValueError(f"corrected receipt disagrees about {name}")
        return read_pinned(root, name, products[name])

    assignments = json.loads(read_product("assignments.json"))["rows"]
    contrasts = json.loads(read_product("contrasts.json"))["rows"]
    transfer = {}
    if transfer_product:
        from .study_resource_measurements import BOUNDED_SCHEMA

        path, pin = transfer_product
        transfer = checked(json.loads(read_pinned(path.parent.resolve(), path.name, pin)), BOUNDED_SCHEMA)
        expected = {trial for trial, assignment in assignments.items() if assignment["workflow"] == "noaa"}
        if transfer["release_sha256"] != release_sha256 or transfer["measurements"]["full"].keys() != expected:
            raise ValueError("transfer measurements differ from the corrected NOAA population")
    by_trial = {}
    for line in read_product("events.jsonl").splitlines():
        event = json.loads(line)
        target = event.get("target") or {}
        if (event["actor"] in {"worker", "solver"}
                and (event["operation"] == "project-open"
                     or (event["operation"] in {"open", "seed-open", "staged-open"} and isinstance(target, dict)
                         and any(str(target.get(k, "")).startswith("/shared-project/")
                                 for k in ("path", "resolved_path"))))):
            by_trial.setdefault(event["trial"], []).append(event)
    rows, source_pins = {}, {}
    for workflow, edition in sorted(release["inputs"]["editions"].items()):
        evidence = (Path(edition["root"]) / "evidence").resolve()
        lock = json.loads(read_pinned(evidence, "campaign-lock.json", edition["campaign"]))
        inputs = Evidence(evidence, lock["sealed"])
        history_name = f"{edition['root']}/workflows/{workflow}/history/history.json"
        for block_index, block in enumerate(lock["workflows"][workflow]["blocks"][:5]):
            for slot_index, slot in enumerate(block["slots"]):
                key = slot["id"]
                a = assignments[key]
                if key in rows or (a["workflow"], a["block"], a["profile"]) != (workflow, block["id"], slot["profile"]):
                    raise ValueError(f"assignment differs from corrected edition: {key}")
                disclosure = a["disclosure"]
                profile = a["profile"]
                settings = dict(project=profile in "AB", archive=profile in "AD")
                if not disclosure["witnessed"] or (disclosure["assigned"], disclosure["settings"]) != (profile, settings):
                    raise ValueError(f"disclosure differs from assignment: {key}")
                for source in [disclosure["plan"], *disclosure["issuer_records"]]:
                    inputs.record(source)
                plan = inputs.record(disclosure["plan"])
                archive = key.partition("/")[0] + "/agent-records.tar.gz"
                rules = installation(profile, plan, inputs.archive(archive), archive, inputs.pins,
                                     slot["raw"].get("site_boundary"), inputs)
                whole = a["effective_policy"]
                seen = observations(a["work"], rules.pop("refusals"),
                                    no_workers=whole["status"] == "no_workers")
                if transfer and workflow == "noaa":
                    measured = transfer["measurements"]["full"][key]["worker_image_proxy_connects_with_transfer"]
                    seen["local_proxy_connections_with_transfer"] = {
                        k: v for k, v in measured.items() if k != "rank_answers"}
                    seen["local_proxy_connections_with_transfer"]["observation"] = dict(
                        file=str(transfer_product[0]), sha256=transfer_product[1],
                        pointer=f'/measurements/full/{key.replace("/", "~1")}/worker_image_proxy_connects_with_transfer')
                seen["project_path_opens"] = dict(window="attributed workload opens, see each operation",
                                                 witnesses=by_trial.get(key, []),
                                                 subtotal=len(by_trial.get(key, [])),
                                                 total=0 if whole["status"] == "no_workers" else None,
                                                 coverage="no_workers" if whole["status"] == "no_workers" else
                                                 "positive witnesses only for the named project path")
                for value in seen.values():
                    if value and value.get("observation", {}).get("file") == "history.json":
                        value["observation"] = dict(value["observation"], file=history_name,
                                                    sha256=edition["history"])
                escaped = key.replace("~", "~0").replace("/", "~1")
                rows[key] = dict(id=key, workflow=workflow, block=a["block"], profile=profile,
                                 science=a["science"], assigned_settings=settings, disclosure=disclosure,
                                 assignment_source=ref("campaign-lock.json",
                                     f"/workflows/{workflow}/blocks/{block_index}/slots/{slot_index}"),
                                 whole_profile=whole, observations=seen,
                                 corrected_assignment_source=ref(canonical["root"] + "/assignments.json",
                                                                 f"/rows/{escaped}"), **rules)
        source_pins[workflow] = dict(root=edition["root"], campaign_lock=edition["campaign"],
                                     verified_sources=dict(inputs.used))
    if set(rows) != set(assignments) or len(rows) != 80:
        raise ValueError("policy evidence differs from the corrected assignment population")
    cells = paper_cells(rows)
    all_jobs = [job for row in rows.values() for job in row["jobs"].values()]
    all_hosts = [host for job in all_jobs for host in job["hosts"].values()]
    all_ranks = [rank for host in all_hosts for rank in host["ranks"].values()]
    scopes = dict(
        accepted_jobs=len(all_jobs),
        step_hosts=dict(expected=sum(len(j["expected_hosts"]) for j in all_jobs),
                        archive_attachments=sum(h["archive_attachment"]["status"] == "verified" for h in all_hosts)),
        ranks=dict(expected=sum(job["expected_ranks"] for job in all_jobs),
                   mount_views=sum(r["mount"]["status"] == "verified" for r in all_ranks),
                   archive_launch_joins=sum(r["archive"]["status"] == "verified" for r in all_ranks)),
    )
    bounded_rows = {(r["blocks"][0], r["measurement"], pair): delta
                    for r in transfer.get("contrasts", {}).get("full", []) if len(r["blocks"]) == 1
                    for pair, delta in r["deltas"].items()}
    projected = []
    for row in contrasts:
        delta = bounded_rows.get((row["block"], row["observable"], row["pair"]))
        if row["workflow"] == "noaa" and delta is not None:
            previous = row["historical_contrast"]
            row = dict(row, historical_contrast=delta, point=delta["point"])
            for arm in ("source", "destination"):
                measure = transfer["measurements"]["full"][row[arm]][row["observable"]]
                row[arm + "_value"] = {k: measure[k] for k in row[arm + "_value"] if k in measure}
                row[arm + "_value"]["bounds"] = measure["bounds"]
                row[arm + "_value"]["observation"] = dict(
                    measure["observation"], file=str(transfer_product[0]), sha256=transfer_product[1])
            row["arm_difference"] = compare(row["source_value"], row["destination_value"])
            projected.append(dict(policy_evidence_contrast(row, rows[row["source"]], rows[row["destination"]]),
                                  historical_contrast=previous, transfer_contrast=delta))
        else:
            projected.append(policy_evidence_contrast(row, rows[row["source"]], rows[row["destination"]]))
    header = dict(schema="ambit.isc-policy-evidence/v1", release_sha256=release_sha256,
                  release=str(release_path), inputs=source_pins,
                  reader_sha256={str(path): digest(path.read_bytes()) for path in
                                 (Path("src/ambit/study_policy_evidence.py"), Path("src/ambit/study_propagation.py"))},
                  corrected_products={name: products[name] for name in
                                      ("assignments.json", "contrasts.json", "events.jsonl")})
    if transfer_product:
        header["transfer_measurement_product"] = dict(path=str(transfer_product[0]), sha256=transfer_product[1])
    tables = {
        "policy-evidence.json": encode(dict(**header, windows=dict(mount=MOUNT_WINDOW, archive=ARCHIVE_WINDOW),
                                           rows=rows, cells=cells, scopes=scopes)),
        "policy-contrasts.json": encode(dict(**header, rows=projected)),
        "paper-table.md": paper_table(cells).encode(),
    }
    summary = dict(assignments=len(rows), disclosed=sum(r["disclosure"]["witnessed"] for r in rows.values()),
                   whole=dict(Counter(r["whole_profile"]["status"] for r in rows.values())),
                   rules={rule: dict(Counter(r["rules"][rule]["status"] for r in rows.values())) for rule in RULES},
                   refusal_jobs=sum(c["jobs_with_tunnel_refusal"] for c in cells),
                   contrast_rows=len(projected), exact_signed=sum(r["signed_value_exact"] for r in projected),
                   scopes=scopes)
    with publication(destination) as target:
        for name, raw in tables.items():
            (target / name).write_bytes(raw)
        (target / "receipt.json").write_bytes(encode(dict(**header, summary=summary,
                                                         products={n: digest(raw) for n, raw in tables.items()})))
    return summary
