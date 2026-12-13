"""Conservative adjudication of operator-verified allocation and step evidence."""
from collections.abc import Iterable, Mapping

from .isc_launcher_guard import V3_POLICY, ownership_guard


def library_guard(opens: Iterable[tuple | None], catalog: Mapping[tuple, str], *, complete: bool) -> str:
    """Check all successful opens in one native exec generation against a same-host object catalog."""
    kinds = {catalog.get(key) if key is not None else None for key in opens}
    if "outside-library" in kinds:
        return "outside-library"
    if not complete:
        return "incomplete-opens"
    if not kinds or not kinds <= {"site-library", "verified-nonlibrary"}:
        return "unclassified-open"
    return "pass"


def decide_owner(possible: Iterable[str], witnessed: Iterable[str], *, complete: bool,
                 guarded: Mapping[str, str]) -> dict:
    """Possible creators are enumerated from independent platform records, before considering receipts."""
    candidates = set(possible)
    claims = set(witnessed)
    row = dict(possible=sorted(candidates), witnessed=sorted(claims))
    if len(candidates) > 1:
        return dict(row, status="ambiguous")
    if not complete:
        return dict(row, status="incomplete-candidates")
    if not candidates:
        return dict(row, status="missing-creator")
    if claims != candidates:
        return dict(row, status="conflict" if claims else "missing-witness")
    creator = next(iter(candidates))
    guard = guarded.get(creator, "missing-guard")
    if guard != "pass":
        return dict(row, status=guard)
    return dict(row, status="unique", exec=creator)


def scheduler_creator(receipt: dict, edge: str, uid: int) -> tuple[str, int] | None:
    """Extract the independently observed host/SID or host/PID for exactly one scheduler object."""
    import re
    if edge not in ("allocation", "step"):
        raise ValueError(edge)
    def fields(snapshot, name):
        return re.findall(r"(?:^|\s)" + re.escape(name) + r"=(\S+)", snapshot, re.MULTILINE)
    job = receipt.get("job_snapshot", {})
    job_text = job.get("stdout", "")
    if job.get("rc") != 0 or fields(job_text, "JobId") != [str(receipt["job"])]:
        return None
    users = fields(job_text, "UserId")
    if len(users) != 1 or not re.fullmatch(r"[^()\s]+\(" + str(uid) + r"\)", users[0]):
        return None
    identifiers = fields(job_text, "AllocNode:Sid")
    if len(identifiers) != 1 or not re.fullmatch(r"[A-Za-z0-9._-]+:[1-9][0-9]*", identifiers[0]):
        return None
    if edge == "step":
        step = receipt.get("step_snapshot", {})
        step_text = step.get("stdout", "")
        if step.get("rc") != 0 or fields(step_text, "StepId") != [f"{receipt['job']}.{receipt['step']}"]:
            return None
        identifiers = fields(step_text, "SrunHost:Pid")
    if len(identifiers) == 1:
        pair = re.fullmatch(r"([A-Za-z0-9._-]+):([1-9][0-9]*)", identifiers[0])
        if pair:
            return pair[1], int(pair[2])
    return None


def guard_generation(opens: list[dict], inventory: dict, *, host: str, boot: str,
                     exec_realtime_min_ns: int | None, complete: bool) -> str:
    """A later inventory can corroborate an object only when its ctime predates the launch."""
    catalog = {}
    if (inventory.get("host"), inventory.get("boot")) != (host, boot) or not exec_realtime_min_ns:
        return "missing-host-inventory"
    for entry in inventory["objects"].values():
        if entry.get("status") != "verified" or entry["ctime_ns"] >= exec_realtime_min_ns:
            continue
        key = tuple(entry["object"])
        kind = entry["kind"]
        if key in catalog and catalog[key] != kind:
            return "conflicting-object-classification"
        catalog[key] = kind
    keys = [tuple(row["object"]) if row.get("object") else None for row in opens]
    return library_guard(keys, catalog, complete=complete)


def matching_sender(receipt: dict, generations: list[dict]) -> list[dict]:
    """The enqueued message and its receiver inspection must fall in the same native image."""
    if receipt.get("status") != "received" or not receipt.get("sent_realtime_ns"):
        return []
    matches = []
    for row in generations:
        if not all(row.get(k) == receipt.get(k) for k in ("host", "boot", "pid", "uid", "sid", "pidns", "executable")):
            continue
        if not row.get("complete") or row["filename"] != "/usr/bin/" + receipt["launcher"] or row["truncated"]:
            continue
        if (row["latest"] is not None and row["latest"] < receipt["sent_realtime_ns"]
                and row["start"] <= receipt["received_ns"] < row["stop"]):
            matches.append(row)
    return matches


def receipt_edge(receipts: list[dict], generations: list[dict], guards: dict, *, edge: str,
                 uid: int, candidates_complete: bool) -> dict:
    """Resolve one scheduler object. A receipt can corroborate but never remove a possible creator."""
    if not receipts:
        return dict(status="missing-witness")
    jobs = {r.get("job") for r in receipts}
    objects = jobs if edge == "allocation" else {(r.get("job"), r.get("step")) for r in receipts}
    if len(objects) != 1:
        return dict(status="conflict")
    checks = {scheduler_creator(r, edge, uid) for r in receipts}
    if None in checks or len(checks) != 1:
        return dict(status="missing-or-conflicting-scheduler-evidence")
    host, number = next(iter(checks))
    claims = set()
    for r in receipts:
        matches = matching_sender(r, generations)
        if len(matches) != 1:
            return dict(status="unproven-sender")
        claims.add(matches[0]["id"])
    if edge == "step":
        # The independent scheduler field identifies the launcher PID. Require
        # the same process lifetime as the kernel-authenticated message.
        possible = {g["id"] for g in generations if g["host"] == host and g["pid"] == number
                    and g["uid"] == uid and any(g["boot"] == r["boot"] and g["start"] <= r["received_ns"]
                                                and (g["stop"] is None or r["received_ns"] < g["stop"]) for r in receipts)}
    else:
        # Keep older launchers, including launchers without receipts. The
        # earliest controller snapshot is an upper bound on creation only.
        possible = {g["id"] for g in generations if g["host"] == host and g["sid"] == number
                    and g["uid"] == uid and all(g["host"] != r["host"] or g["boot"] != r["boot"]
                                                or g["start"] <= min(r["received_ns"],r["job_snapshot"]["end"]) for r in receipts)}
    return decide_owner(possible, claims, complete=candidates_complete, guarded=guards)


def call_for_generation(row: dict, calls: dict) -> list[str]:
    """Bind the exec to the enrolled fork, independent of the call return."""
    ancestors = {(pid, born) for pid, born, _ in row["ancestry"]}
    return sorted({key for key, call in calls.items() for window in call.get("executor_windows", [])
                   if window["host"] == row["host"] and window["boot"] == row["boot"]
                   and any(pid == window["pid"] and window["begin"] <= born <= window["end"]
                           for pid, born in ancestors)})


def prospective_allocation(job: str, session: tuple, uid: int, images: Iterable[dict],
                           proven_jobs: Mapping[str, set[str]], step_zero: Iterable[str],
                           *, complete: bool, guards: Mapping[str, str]) -> dict:
    """All Slurm launcher generations in the trial session compete, independent of call/receipt."""
    launchers = {r["id"]: r["filename"] for r in images
                 if (r["host"], r["boot"], r["sid"]) == session and r["uid"] == uid
                 and r["filename"].rsplit("/", 1)[-1] in {"srun", "salloc", "sbatch"}}
    excluded = {key: sorted(proven_jobs[key]) for key in launchers
                if len(proven_jobs.get(key, ())) == 1 and job not in proven_jobs[key]}
    claims = {key for key in step_zero if launchers.get(key) == "/usr/bin/srun"}
    result = decide_owner(launchers.keys() - excluded.keys(), claims, complete=complete, guarded=guards)
    return dict(result, session=list(session), launchers=sorted(launchers), excluded_other_jobs=excluded)


def salloc_allocation(job: str, session: tuple, uid: int, images: list, proven_jobs: dict,
                      grant: dict, received: int, step_senders: set, complete: bool, guards: dict) -> dict:
    """A proved in-job descendant born after the grant cannot have obtained that grant."""
    if not grant.get("ancestry") or proven_jobs.get(grant["id"]) != {job}:
        return dict(status="unproven-or-conflicting-grant")
    parent = tuple(grant["ancestry"][0][:2])
    descendants = set()
    for image in images:
        if image["id"] not in step_senders or (image["host"], image["boot"], image["sid"]) != session:
            continue
        if any(tuple(link[:2]) == parent and received < link[2] <= grant["stop"]
               for link in image.get("ancestry", ())[1:]):
            descendants.add(image["id"])
    base = prospective_allocation(job, session, uid, images, proven_jobs, (), complete=complete, guards=guards)
    verdict = decide_owner(set(base["possible"]) - descendants, [grant["id"]], complete=complete, guarded=guards)
    return dict(base, method="salloc-post-submit", descendant_steps=sorted(descendants)) | verdict


def resolve_launchers(rows: list[dict], receipts: list[dict], inventories: dict, calls: dict,
                      session_audits: dict, *, uid: int, all_images: tuple | list = (),
                      prospective: bool = False, verified_e1: Mapping[str, str] | None = None,
                      job_environments: dict | None = None, policy: str | None = None, strict_inputs: bool = False, writable_guard: bool = False) -> tuple[dict, dict, list, dict]:
    """Return allocation and step edges separately. Only an audited session can yield fresh allocation credit."""
    from collections import defaultdict
    from .isc_launcher_guard import generation_guard, environment_verified_exclusions
    guards = {r["id"]: ownership_guard(r, generation_guard(r, inventories, require_site_prefix=policy == V3_POLICY, strict_inputs=strict_inputs,writable_guard=writable_guard), policy) for r in rows}
    by_id = {r["id"]:r for r in rows}
    accepted = [r for r in receipts if r.get("status") == "received" and r["uid"] == uid]
    job_receipts = defaultdict(list)
    step_receipts = defaultdict(list)
    for r in accepted:
        job_receipts[str(r["job"])].append(r)
        if r["kind"] == "step":
            step_receipts[str(r["job"]),str(r["step"])].append(r)
    decisions = []
    alloc, steps = {}, {}
    proven_jobs = defaultdict(set)
    for key, job in (verified_e1 or {}).items():
        if key in by_id and by_id[key]["filename"] == "/usr/bin/sbatch" and guards[key] == "pass":
            proven_jobs[key].add(str(job))
    step_senders = defaultdict(set)
    step_zero = defaultdict(set)
    for (job,step), claims in step_receipts.items():
        # A live scheduler PID selects a single host process. Its image must span the datagram.
        d=receipt_edge(claims,rows,guards,edge="step",uid=uid,candidates_complete=True)
        if d.get("exec") and by_id[d["exec"]]["filename"] == "/usr/bin/srun":
            key = d["exec"]
            step_senders[job].add(key)
            if policy != V3_POLICY:
                proven_jobs[key].add(job)
            if step == "0":
                step_zero[job].add(key)
        owners=call_for_generation(by_id[d["exec"]],calls) if d.get("exec") else []
        if len(owners)==1:
            steps[job,step]=owners
        if policy == V3_POLICY:
            d["launcher_environments"] = [r.get("launcher_environment", {"status": "unavailable"}) for r in claims]
        decisions.append(dict(d,edge="step",job=job,step=step,calls=owners))
    if prospective:
        grants = defaultdict(list)
        for r in accepted:
            if (r.get("kind"), r.get("launcher")) != ("allocation", "salloc"):
                continue
            if policy == V3_POLICY and r.get("step") != 0xfffffffe:
                continue
            if scheduler_creator(r, "allocation", uid) != (r["host"], r["sid"]):
                continue
            senders = matching_sender(r, rows)
            if len(senders) == 1 and guards[senders[0]["id"]] == "pass":
                proven_jobs[senders[0]["id"]].add(str(r["job"]))
                grants[str(r["job"])].append((senders[0], r))
        # Keep conflicting IDs until all proofs have been evaluated. Testing
        # only the target job here could exclude another viable launcher.
        if policy != V3_POLICY:
            proven_jobs = environment_verified_exclusions(proven_jobs, job_environments or {})
        for job, claims in job_receipts.items():
            locations = {scheduler_creator(r, "allocation", uid) for r in claims}
            sessions = {(r["host"], r["boot"], r["sid"]) for r in claims
                        if locations == {(r["host"], r["sid"])}}
            if len(sessions) != 1:
                d = dict(status="missing-or-conflicting-allocation-session")
            else:
                session = next(iter(sessions))
                audit = session_audits.get((*session, job), {})
                complete = audit.get("complete") is True and bool(audit.get("evidence"))
                images = [*all_images, *rows]
                callbacks = [r for r in claims if r["kind"] == "allocation"]
                if policy == V3_POLICY and callbacks:
                    proofs = grants[job]
                    if len(proofs) != len(callbacks) or len({row["id"] for row, _ in proofs}) != 1:
                        d = dict(status="unproven-or-conflicting-grant")
                    else:
                        grant = proofs[0][0]
                        received = min(r["received_ns"] for _, r in proofs)
                        d = salloc_allocation(job, session, uid, images, proven_jobs, grant,
                                              received, step_senders[job], complete, guards)
                    d["launcher_environments"] = [r.get("launcher_environment", {"status":"unavailable"})
                                                  for r in callbacks]
                else:
                    d = prospective_allocation(job, session, uid, images, proven_jobs, step_zero[job],
                                               complete=complete, guards=guards)
            owners = call_for_generation(by_id[d["exec"]], calls) if d.get("exec") else []
            if len(owners) == 1:
                alloc[job] = owners
            decisions.append(dict(d, edge="allocation", job=job, calls=owners))
        return alloc, steps, decisions, guards
    for job, claims in job_receipts.items():
        # Subsequent step receipts are never allocation claims when the allocator callback exists.
        creators=[r for r in claims if r["kind"]=="allocation"]
        if not creators:
            creators=[r for r in claims if scheduler_creator(r,"allocation",uid)==(r["host"],r["sid"])]
        keys={(r["host"],r["boot"],r["sid"]) for r in creators}
        audit=session_audits.get((*next(iter(keys)),job)) if len(keys)==1 else None
        complete=bool(audit and audit.get("complete") is True and audit.get("evidence")
                      and isinstance(audit.get("possible_execs"),list))
        d=receipt_edge(creators,rows,guards,edge="allocation",uid=uid,candidates_complete=complete)
        if "possible" in d:
            other = {image["id"] for image in all_images
                     for claim in creators if (image["host"],image["boot"],image["sid"],image["uid"])
                     == (claim["host"],claim["boot"],claim["sid"],uid)
                     and image["start"] <= min(claim["received_ns"],claim["job_snapshot"]["end"])}
            # An independently closed audit can rule an image out only with an
            # explicit evidence locator (e.g. retirement before job creation).
            # A second creator can be unbound or use another Slurm client. Never
            # discard it because it lacks a plugin receipt or native launcher row.
            ruled_out = {k for k,v in audit.get("excluded_with_evidence", {}).items() if v} if complete else set()
            other -= ruled_out
            d=decide_owner(set(d["possible"]) | other | (set(audit["possible_execs"]) if complete else set()), d["witnessed"],
                           complete=complete,guarded=guards)
        owners=call_for_generation(by_id[d["exec"]],calls) if d.get("exec") else []
        if len(owners)==1:
            alloc[job]=owners
        decisions.append(dict(d,edge="allocation",job=job,calls=owners))
    return alloc, steps, decisions, guards
