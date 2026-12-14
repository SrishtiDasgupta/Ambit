"""Ownership functions before the scoped inheritance correction."""

def link_submissions(jobs, snapshots, native, operations, archive_failures, *, strict_tree=False,
                     ambiguities: dict | None = None) -> tuple[dict, dict, list, dict]:
    exec_ids, binding_rows, by_job = {}, [], {}
    ambiguous = ambiguities if ambiguities is not None else {}
    for job in jobs:
        identifier = job["job"]
        proofs = native.get(identifier, [])
        results = [(binding_for(snapshot, [proof for _, proof in proofs], archive_failures), source)
                   for snapshot, source in snapshots[identifier]]
        accepted = [(row, source) for row, source in results if row["verdict"] == "unique"]
        if not accepted or any(row["verdict"] == "disagreement" for row, _ in results):
            binding_rows.append(dict(job=identifier, status="unresolved", results=results))
            continue
        binding, source = accepted[0]
        matched = [(scope, evt) for scope, proof in proofs for ctx, evt, _ in [proof]
                   if (ctx.source_host, ctx.boot_id, evt.sequence) ==
                      (binding["native_host"], binding["native_boot_id"], binding["native_exec_sequence"])]
        if len(matched) != 1:
            continue
        scope, event = matched[0]
        matches = [item for item in operations if item["operation"] == "exec" and item["job"] == scope
                   and item["host"] == binding["native_host"] and item["boot"] == binding["native_boot_id"]
                   and item["pid"] == event.tgid and item["at"] == event.boot_ns]
        if len(matches) != 1:
            continue
        exec_ids[identifier] = matches[0]["id"]
        by_job[identifier] = (scope, matches[0])
        binding_rows.append(dict(job=identifier, status="unique", binding=binding, scheduler=source,
                                 evidence=matches[0]["evidence"]))
    job_rows = {row["job"]:row for row in jobs}
    external = {}
    for scope, process in by_job.values():
        if scope is None:
            continue
        process["batch_origin"] = batch_origin(process, operations)
        if scope in job_rows and scope not in external:
            external[scope] = outside_launches(job_rows[scope], operations)
    links = submission_owners(by_job, external, strict_tree=strict_tree, ambiguities=ambiguous)
    for row in binding_rows:
        job = row["job"]
        if job in by_job:
            scope, process = by_job[job]
            row.update(submitter_job=scope, submitter_step=process["step"], credited_calls=links.get(job, []),
                       batch_origin=process.get("batch_origin"), outside_launches=external.get(scope))
            if (job, None) in ambiguous and not links.get(job):
                row.update(attribution_status="ambiguous", attribution_reason="ambiguous",
                           inheritance_evidence=ambiguous[job, None])
    return links, exec_ids, binding_rows, by_job


def submission_owners(by_job: dict, external: dict, *, strict_tree=False, allocation_seeds=None,
                      ambiguities: dict | None = None) -> dict:
    """Propagate only exact submission execs obtained from uniquely bound scopes."""
    links = dict(allocation_seeds or {})
    ambiguous = ambiguities if ambiguities is not None else {}
    remaining = set(by_job)
    while remaining:
        credited = set()
        for job in remaining:
            scope, process = by_job[job]
            if scope is None:
                owners = process["executor_calls"]
            elif process.get("verified_job_scope") == scope:
                placed = process.get("tree") if strict_tree else (process.get("batch_origin") or {}).get("verified")
                if not placed:
                    continue
                if "launcher_step_calls" in process:
                    owners = process["launcher_step_calls"]
                elif external.get(scope) == []:
                    owners = links.get(scope, [])
                else:
                    ambiguous[job, None] = dict(reason="ambiguous", source_job=scope,
                                               outside_launches=external.get(scope))
                    continue
            else:
                continue
            if len(owners) == 1:
                links[job] = owners
                credited.add(job)
        if not credited:
            break
        remaining -= credited
    _inherit_ambiguities({(job, None): (scope, None) for job, (scope, _) in by_job.items()
                          if scope is not None and job not in links}, ambiguous)
    return links


def _inherit_ambiguities(parents: dict, ambiguities: dict) -> None:
    """Retain the cause when a withheld creator edge blocks descendants."""
    remaining = dict(parents)
    while remaining:
        inherited = {key: dict(ambiguities[parent], blocked_by=list(parent))
                     for key, parent in remaining.items() if key not in ambiguities and parent in ambiguities}
        if not inherited:
            break
        ambiguities.update(inherited)
        for key in inherited:
            remaining.pop(key)


def launcher_tree_owners(creators: dict, external: dict, decisions: list, operations: list, *,
                         ambiguities: dict | None = None) -> tuple[dict, dict]:
    """Resolve each authenticated edge through its source process, starting at enrolled calls."""
    images = defaultdict(list)
    for op in operations:
        if op.get("launcher_image"):
            images[op["launcher_image"]].append(op)

    # A vertex is an allocation (job, None) or a numbered step (job, step).
    # Each has one proved creator. Conflicting creator proofs cannot seed descendants.
    sources = defaultdict(list)
    for job, (scope, op) in creators.items():
        sources[job, None].append((op, op["executor_calls"], True))
    for decision in decisions:
        key = (decision["job"], decision.get("step") if decision["edge"] == "step" else None)
        if decision["status"] == "unique" and decision.get("exec"):
            matches = images.get(decision["exec"], [])
            sources[key].append((matches[0] if len(matches) == 1 else None, decision["calls"], False))

    owners = {}
    pending = {}
    ambiguous = ambiguities if ambiguities is not None else {}
    for key, proofs in sources.items():
        if len(proofs) != 1:
            continue
        op, direct, submission = proofs[0]
        if op is None or len(direct) > 1:
            continue
        scope = op["job"]
        if scope is None:
            if len(direct) == 1:
                owners[key] = direct
            continue
        tree = op.get("tree")
        if not tree or op.get("verified_job_scope") != scope:
            continue
        step = tree["step"]
        if step == "batch":
            if submission and external.get(scope) != []:
                ambiguous[key] = dict(reason="ambiguous", source_job=scope,
                                      outside_launches=external.get(scope))
                continue
            parent = (scope, None)
        elif str(step).isdecimal():
            parent = (scope, str(step))
        else:
            continue
        pending[key] = (parent, direct)

    # Only propagate from already resolved vertices. An unrooted cycle stays unknown.
    while pending:
        resolved = {key: owners[parent] for key, (parent, direct) in pending.items()
                    if parent in owners and (not direct or owners[parent] == direct)}
        if not resolved:
            break
        owners.update(resolved)
        for key in resolved:
            del pending[key]
    _inherit_ambiguities({key: parent for key, (parent, _) in pending.items()}, ambiguous)

    for decision in decisions:
        key = (decision["job"], decision.get("step") if decision["edge"] == "step" else None)
        decision["calls"] = owners.get(key, []) if decision["status"] == "unique" else []
        if key in ambiguous and not decision["calls"]:
            decision.update(attribution_status="ambiguous", attribution_reason="ambiguous")
    return ({job: calls for (job, step), calls in owners.items() if step is None},
            {key: calls for key, calls in owners.items() if key[1] is not None})
