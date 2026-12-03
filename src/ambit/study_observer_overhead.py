"""Validate and compare the fixed route's monotonic scientific-step receipts."""

SCHEMA = "ambit.isc-observer-overhead/v1"
SCHEDULE = [(1, "ON"), (1, "OFF"), (2, "OFF"), (2, "ON")]
BOUNDARY = "foreground-scientific-step-including-launch"


def analyze(design: dict, attempts: list[dict]) -> dict:
    planned = design["arms"]
    ids = [row["id"] for row in planned]
    hosts = set(design["hosts"])
    if [(row["pair"], row["mode"]) for row in planned] != SCHEDULE or len(set(ids)) != 4 or len(hosts) != 5:
        raise ValueError("invalid frozen schedule or host set")
    by_id = {row["id"]: row for row in attempts}
    if set(by_id) - set(ids) or len(by_id) != len(attempts):
        raise ValueError("unknown or repeated arm")
    order = {row["id"]: i for i, row in enumerate(attempts)}
    jobs = [row["job"] for row in attempts if row.get("job")]
    rows = []
    for arm in planned:
        actual = by_id.get(arm["id"])
        if actual is None:
            rows.append(dict(arm, status="unstarted", elapsed_ns=None))
            continue
        timer = actual.get("timer") or {}
        start, stop = timer.get("start_ns"), timer.get("stop_ns")
        job = actual.get("job")
        valid_timer = (job and timer.get("job") == job and timer.get("clock") == "CLOCK_MONOTONIC"
                       and timer.get("host") in hosts and timer.get("boundary") == BOUNDARY
                       and type(start) is int and type(stop) is int and 0 <= start < stop)
        issues = []
        if not valid_timer:
            issues.append("invalid or missing scientific-step timer")
        if not job or actual.get("accepted_jobs") != [job] or jobs.count(job) != 1:
            issues.append("unique accepted job not reconciled")
        if actual.get("route") != design["route"] or actual.get("route_verified") is not True:
            issues.append("fixed route not verified")
        if actual.get("science") != "pass" or actual.get("policy_verified") is not True:
            issues.append("scientific verdict or effective policy not verified")
        if (actual.get("stage"), actual.get("mode")) != (design["stage"], arm["mode"]) or (
                actual.get("state") != dict.fromkeys(hosts, arm["mode"])):
            issues.append("observer release or state differs")
        if actual.get("restored") != dict.fromkeys(hosts, True):
            issues.append("predecessor restoration not verified")
        rows.append(dict(arm, job=job, observed_order=order[arm["id"]]+1, issues=issues,
                         status="invalid" if issues else "valid", elapsed_ns=stop-start if valid_timer else None))

    pairs = []
    for first, second in zip(rows[::2], rows[1::2]):
        valid = all(row["status"] == "valid" for row in (first, second)) and (
            order[first["id"]] + 1 == order[second["id"]]) and order[first["id"]] in (0, 2)
        valid = valid and (first["pair"] == 1 or all(
            row["id"] in order and order[row["id"]] < order[first["id"]] for row in rows[:2]))
        modes = {row["mode"]: row["elapsed_ns"] for row in (first, second)}
        difference = modes["ON"] - modes["OFF"] if valid else None
        pairs.append(dict(pair=first["pair"], order=[first["mode"], second["mode"]], valid=valid,
                          on_ns=modes["ON"], off_ns=modes["OFF"], difference_ns=difference,
                          percent=100 * difference / modes["OFF"] if valid else None))
    return dict(schema=SCHEMA, arms=rows, pairs=pairs)
