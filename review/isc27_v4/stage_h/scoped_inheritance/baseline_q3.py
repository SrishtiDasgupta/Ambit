def printed_submissions(native, operations, job_calls, failures, jobs=()) -> dict:
    """One exact E1 print, one sbatch image, one witnessed origin."""
    if failures:
        return {}
    executions = defaultdict(list)
    for op in operations:
        if op["operation"] == "exec" and op["filename"] == "/usr/bin/sbatch":
            executions[op["job"], op["host"], op["boot"], op["pid"], op["at"]].append(op)
    inventory = {j["job"]: j for j in jobs}
    external = {}
    submissions = {}
    for job, proofs in native.items():
        if len(proofs) != 1:
            continue
        scope, (ctx, event, output) = proofs[0]
        matches = executions[scope, ctx.source_host, ctx.boot_id, event.tgid, event.boot_ns]
        if len(matches) != 1:
            continue
        op, = matches
        if scope is None:
            owners = op["executor_calls"]
        else:
            if not op.get("tree") or op.get("verified_job_scope") != scope or scope not in inventory:
                continue
            if scope not in external:
                external[scope] = outside_launches(inventory[scope], operations)
            owners = op.get("launcher_step_calls", job_calls.get(scope, []) if external[scope] == [] else [])
        if len(owners) == 1:
            locator = dict(op["evidence"])
            locator.pop("ordinal", None)
            locator.update(record_kind="sbatch_stdout", tgid=event.tgid,
                           exec_boot_ns=event.boot_ns, boot_ns=output.boot_ns,
                           bytes_written=output.bytes_written, printed=output.prefix.decode("ascii").strip())
            submissions[job] = dict(call=owners[0], evidence=[op["evidence"], locator])
    return submissions
