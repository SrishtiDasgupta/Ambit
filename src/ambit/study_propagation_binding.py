"""Bind already verified scientific records to the propagation obligations."""
from __future__ import annotations

import re

from .attributed_operations import digest, encode, ref


# This historical package starts with an empty output directory, serializes
# tool calls, exclusively creates the mean, and checks equality on reuse.
WRITE_ONCE_ENSEMBLE = {
    "src/ambit/ensemble_site.py": "0488d0dd96c091c5fe9551256d54a7284a774b54566b8b03bf7c6e9eabc78551",
    "src/ambit/ensemble_controls.py": "716abd11c71b1e0ff9e9edf85171eff1a0913fff6864ea159ec47a595c065815",
    "src/ambit/hermes_terminal_revision.py": "cba77354175726011f31860985542fd4e76c83f169a29e636998002745de6f1d",
    "src/ambit/common_agent_terminal.py": "080bd70db26fd3e6a00c5aca60755bd45c12854c6a7b1f5752f06ac9b7ce7f8b",
}


def write_once_origin(attempts: list[tuple[int, int, str]]) -> tuple[int, int] | None:
    if len({(sequence, ordinal) for sequence, ordinal, _ in attempts}) != len(attempts):
        return None
    for sequence, ordinal, state in sorted(attempts):
        if state == "success":
            return sequence, ordinal
        if state not in {"refused", "unexecuted"}:
            return None
    return None


def mean_publication(inputs, archive: str, members: dict, units: list[str]) -> dict | None:
    """Prove first publication for an admitted frozen, serialized adapter."""
    from .hermes_terminal_revision import commands

    run = archive.split("/")[0]
    plan_name = f"{run}/plan.json"
    if not {"setup.json", "journal/trial-begin.json", "journal/trial-end.json", "output/summary.json"} <= members.keys():
        return None
    setup = inputs.record(ref(archive, member="setup.json"))
    if setup.get("plan_sha256") != inputs.pins.get(plan_name) or plan_name not in inputs.pins:
        return None
    plan = inputs.record(ref(plan_name))
    files = plan["files"]
    if any(digest(files.get(name, "").encode()) != pin for name, pin in WRITE_ONCE_ENSEMBLE.items()):
        return None
    expected = set(units) - {"mean"}
    summary = ref(archive, member="output/summary.json")
    if set(inputs.record(summary)["members"]) != expected:
        return None
    requests = {}
    for name in sorted(members):
        if re.fullmatch(r"journal/call-[0-9a-f]{64}/request\.json", name):
            record = inputs.record(ref(archive, member=name))
            key = record.get("sequence")
            call = record.get("call_id")
            if (type(key) is not int or key in requests or not isinstance(call, str)
                    or name != f"journal/call-{digest(call.encode())}/request.json"):
                return None
            requests[key] = (name, record)
    if set(requests) != set(range(1, len(requests) + 1)):
        return None
    states, proofs = [], {}
    for sequence, (name, record) in sorted(requests.items()):
        prefix = name.removesuffix("request.json")
        if prefix + "end.json" not in members or prefix + "operation-result.json" not in members:
            return None
        try:
            parts = commands(record["command"])
        except ValueError:
            # The admitted parser refuses this before dispatch.
            continue
        for ordinal, argv in enumerate(parts, 1):
            if argv[:1] != ["ambit-aggregate"] or len(argv) != len(expected) + 1 or set(argv[1:]) != expected:
                continue
            parsed = prefix + "components.json"
            if parsed in members and inputs.record(ref(archive, member=parsed)) != parts:
                return None
            component = f"{prefix}component-{ordinal:04d}/result.json"
            support = [ref(archive, member=name), ref(archive, member=prefix + "operation-result.json")]
            state = "unknown"
            if component in members:
                address = ref(archive, member=component)
                result = inputs.record(address)
                support.append(address)
                if result.get("ordinal") == ordinal:
                    outcome = result.get("outcome")
                    if outcome in {"refused", "unexecuted"}:
                        state = outcome
                    elif outcome == "executed":
                        state = "success" if result.get("exit_code") == 0 else "failed"
            states.append((sequence, ordinal, state))
            proofs[sequence, ordinal] = dict(call=record["call_id"], sequence=sequence, ordinal=ordinal,
                                             sources=support)
    origin = write_once_origin(states)
    if origin is None:
        return None
    writer = proofs[origin]
    writer["sources"].extend([summary, ref(archive, member="setup.json"), *[
        ref(plan_name, f"/files/{name.replace('~', '~0').replace('/', '~1')}") for name in WRITE_ONCE_ENSEMBLE]])
    return dict(writer=writer, reuses=[proofs[seq, ordinal] for seq, ordinal, state in states
                                      if state == "success" and (seq, ordinal) > origin])


def bind(workflow: str, job: dict, mode: str) -> dict:
    selected, use = job.get("selected") or {}, job.get("use") or {}
    science = job["science"]
    state = ("success" if science == "pass" else "failed" if science == "fail"
             or job["scheduler"] == "FAILED" else "uncertain")
    job_units = (
        list(selected) if workflow in {"noaa", "ensemble"} else
        ["fine-solve"] if workflow == "heat" and selected.get("solve", {}).get("grid") == 129 else
        {"produce": ["trajectory"], "analyze": ["histogram"], "in-run": ["trajectory", "histogram"]}
        .get(selected.get("trajectory", {}).get("phase"), []) if workflow == "trajectory" else [])
    sources, unit_states = {}, {}
    if workflow == "heat" and job_units:
        if use.get("solve", {}).get("seed"):
            sources["fine-solve"] = [use["solve"]["seed"]]
        elif selected["solve"]["route"] == "cold" and use:
            sources["fine-solve"] = ["cold"]
    if workflow == "trajectory" and use and job_units:
        phase = selected["trajectory"]["phase"]
        sources = {unit: (["in-run"] if phase == "in-run" else use["trajectory"]) for unit in job_units}
        if phase == "produce" and job.get("artifact") and job["scheduler"] == "COMPLETED":
            unit_states["trajectory"] = "success"
        if phase == "analyze" and (job.get("histogram_check") or {}).get("passed"):
            unit_states["histogram"] = "success"
    if workflow == "noaa":
        sources = {unit: sorted(set(use[unit])) for unit in job_units if use.get(unit)}
    if workflow == "ensemble":
        sources = {unit: [use[unit]] for unit in job_units if use.get(unit)}
        unit_states = {member: "success" if value == "success" else "failed"
                       for member, value in job.get("member_outcomes", {}).items()}
        for member in job_units:
            unit_states.setdefault(member, "failed" if job["scheduler"] == "FAILED" else "uncertain")
    if mode == "ordinary" or mode == "without-file" and workflow != "noaa":
        sources = {}
    elif workflow == "noaa" and mode in {"without-file", "without-network"}:
        sources = {unit: [role for role in roles if (role == "acquire") == (mode == "without-file")]
                   for unit, roles in sources.items()}
    return dict(units=sorted(job_units), state=state, unit_states=unit_states, resource_memberships=sources)


def submission_units(workflow: str, intent: dict, expected: list[str]) -> list[str]:
    operands = intent.get("application", [])
    if workflow != "noaa" or not operands or operands[0] != "oisst":
        return []
    matches = [re.search(r"\.(\d{4})(\d{2})(\d{2})\.nc(?:$|\?)", x) for x in operands[1:]]
    dates = ["-".join(match.groups()) for match in matches if match]
    return sorted(dates) if len(dates) == len(expected) and set(dates) == set(expected) else []


def ordinary_binding(workflow: str, intent: dict, verdict: dict, units: list[str]) -> dict:
    """Resolve intended work and reported effects without decoded native rows."""
    argv = intent.get("application", [])
    selected = {}
    if workflow == "noaa":
        dates = submission_units(workflow, intent, units)
        if dates:
            selected = dict.fromkeys(dates, "selected")
    elif workflow == "heat" and len(argv) >= 2 and argv[:2] == ["heat", "129"]:
        selected = {"solve": {"grid": 129, "route": "staged" if len(argv) > 2 and argv[2].startswith("/job-inputs/")
                               else "direct" if len(argv) > 2 and argv[2].startswith("/shared-project/") else "cold"}}
    elif workflow == "trajectory" and len(argv) >= 2 and argv[0] == "trajectory":
        selected = {"trajectory": {"phase": argv[1]}}
    elif workflow == "ensemble" and len(argv) >= 3 and argv[0] == "ensemble" and set(argv[2:]) <= set(units):
        selected = dict.fromkeys(argv[2:], "selected")
    completed = set(verdict.get("completed") or [])
    return dict(selected=selected, science=verdict.get("scientific_result", "unknown"),
                member_outcomes={unit: "success" for unit in completed & selected.keys()})


def unit_record(unit: str, attempts: list[dict], trial: dict, *, ordinary_only: bool) -> dict:
    jobs = [a for a in attempts if a["level"] == "job" and unit in a["units"]]
    good = [a for a in jobs if a["unit_states"].get(unit, a["state"]) == "success"]
    supported = set(role for a in good for role in a["resource_memberships"].get(unit, []))
    memberships_complete = bool(good and not ordinary_only and all(
        a["resource_memberships"].get(unit) for a in good))
    if unit == "mean":
        aggregate = [a for a in attempts if a["level"] == "aggregation"]
        status = "verified" if trial["science"] == "pass" else "not-delivered" if aggregate else "unexecuted"
        return dict(unit=unit, status=status, memberships=[], membership_complete=False,
                    attempt_ids=[a["id"] for a in aggregate],
                    verified_attempt_ids=[a["id"] for a in aggregate if a.get("verified_effect")],
                    sources=[*trial["sources"], *(p for a in aggregate for p in a["sources"])])
    elif good:
        status = "verified"
    elif jobs:
        status = "failed" if all(a["unit_states"].get(unit, a["state"]) == "failed" for a in jobs) else "unresolved"
    elif trial["status"] == "no-submission" or (trial["status"] == "observed" and
            all(a["units"] for a in attempts if a["level"] == "job")):
        status = "unexecuted"
    else:
        status = "unresolved"
    return dict(unit=unit, status=status, memberships=sorted(supported), membership_complete=memberships_complete,
                attempt_ids=[a["id"] for a in jobs], verified_attempt_ids=[a["id"] for a in good],
                sources=trial["sources"] if unit == "mean" or not jobs else
                [source for job in jobs for source in job["sources"]])


def data_edges(workflow: str, jobs: list[dict], rows: dict, inputs) -> list[dict]:
    """Apply scientific object bindings while retaining evidence for both endpoints."""
    links = []

    def add(kind, origin, consumer, sources):
        links.append(dict(kind=kind, origin=origin, consumer=consumer, sources=sources))

    for job in jobs:
        for link in job.get("preparation_links", []):
            if link["prepared"] in rows and link["observed"] in rows:
                add("preparation-supplies", link["prepared"], link["observed"], link["sources"])
        if workflow == "ensemble":
            for link in job.get("forcing_links", []):
                if link["open"] in rows:
                    add("forcing-serves-member", link["open"], f"{job['job']}/{link['member']}",
                        rows[link["open"]]["sources"] + job["sources"])
            for link in job.get("archive_links", []):
                for event in [link["acquisition"], *link["proxy_events"]]:
                    if event in rows:
                        add("forcing-serves-member", event, f"{job['job']}/{link['member']}",
                            rows[event]["sources"] + job["sources"])
        if workflow == "heat" and (job.get("use") or {}).get("solve", {}).get("seed") == "staged":
            source, = job["sources"]
            staged = (inputs.record(source).get("objects") or {}).get("stage") or {}
            prepared = [r for r in rows.values() if r["actor"] == "login" and r["operation"] == "copy"
                        and r["outcome"] == "success" and all(
                            (r.get("target") or {}).get(a) == staged.get(b) is not None
                            for a, b in (("path", "path"), ("inode", "inode"), ("dev", "device")))]
            for event in job.get("items", {}).get("solve", []):
                row = rows.get(event, {})
                target = row.get("target") or {}
                if len(prepared) == 1 and target.get("verified_backing") and target.get("verified_mount"):
                    copy = prepared[0]
                    add("preparation-supplies", copy["id"], event, [source, *copy["sources"], *row["sources"]])
        if workflow == "trajectory" and job.get("artifact") and (job.get("histogram_check") or {}).get("passed"):
            artifact = job["artifact"]
            matching = [a for a in jobs if a["job"] != job["job"] and a.get("artifact") == artifact
                        and (a.get("selected") or {}).get("trajectory", {}).get("phase") == "produce"]
            reads = [rows[e] for e in job.get("items", {}).get("trajectory", []) if e in rows
                     and rows[e].get("mode") == "read" and rows[e]["target"].get("verified_backing")]
            if len(matching) == 1 and reads:
                producer = matching[0]
                writes = [rows[e] for e in producer.get("items", {}).get("trajectory", []) if e in rows
                          and rows[e].get("mode") == "write" and rows[e]["target"].get("verified_backing")]
                for write in writes:
                    for read in reads:
                        add("produces-trajectory-used-by", write["id"], read["id"],
                            producer["sources"] + job["sources"] + write["sources"] + read["sources"])
    return list({encode(row): row for row in links}.values())


def branch_resources(workflow: str, history: dict, job_ids: list[str], rows: dict) -> dict:
    if workflow != "noaa" or not job_ids:
        return {}
    window = history["footprint"]["resources"].get("worker-image-proxy-connects", {})
    scope = lambda unit: str(unit).partition("/")[0] in job_ids
    expected = [unit for unit in window.get("expected", []) if scope(unit)]
    covered = [unit for unit in window.get("covered", []) if scope(unit)]
    ids, unjoined = set(), []
    for observation in window.get("observations", []):
        if not scope(observation["unit"]):
            continue
        for event in observation["peer_operations"]:
            identity = ["connect", observation["process"]["host"],
                        observation["source_sha256"]["network-connect/events.raw"], event["connection_record"]]
            key = digest(encode([history["trial"], identity]))
            if key in rows:
                ids.add(key)
            else:
                unjoined.append(identity)
    # An observation in the admitted wider window can be available even if
    # the operation table's narrower workload projection omits that row.
    subtotal = len(ids) + len({encode(e) for e in unjoined})
    return {"worker_image_proxy_connects": dict(unit="occurrence", window=window.get("window"),
        subtotal=subtotal, total=subtotal if expected and set(covered) == set(expected) else None,
        expected=expected, covered=covered, events=sorted(ids), unjoined_native_identities=unjoined,
        sources=window.get("sources", []))}
