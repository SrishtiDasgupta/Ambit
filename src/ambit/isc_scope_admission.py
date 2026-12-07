"""Report visible gaps in per-host, boot-clock job-scope admission."""
from __future__ import annotations

from collections.abc import Iterable


def assess_binding(*, capture_started_ns: int, cgroup_first_seen_ns: int | None,
                   binding_ready_ns: int | None, event_times_ns: Iterable[int],
                   cgroup_absent_at_start: bool = True) -> dict:
    """Compare same-host, same-boot witnesses for the admitted job only.

    The first positive cgroup observation is an upper bound on creation time.
    Events must independently identify the job and host. An absent witness in
    the gap supplies no evidence that the gap was quiet.
    """
    clocks = [capture_started_ns]
    if cgroup_first_seen_ns is not None:
        clocks.append(cgroup_first_seen_ns)
    if binding_ready_ns is not None:
        clocks.append(binding_ready_ns)
    events = tuple(event_times_ns)
    if any(type(clock) is not int or clock <= 0 for clock in (*clocks, *events)):
        raise ValueError("invalid boot-clock witness")
    if type(cgroup_absent_at_start) is not bool:
        raise ValueError("initial cgroup observation state must be explicit")
    if binding_ready_ns is not None and (cgroup_first_seen_ns is None
            or binding_ready_ns < max(cgroup_first_seen_ns, capture_started_ns)):
        raise ValueError("capture binding precedes its verified start or cgroup observation")
    flags = []
    if cgroup_first_seen_ns is None:
        flags.append("cgroup-not-seen")
    elif cgroup_absent_at_start and cgroup_first_seen_ns > capture_started_ns:
        flags.append("cgroup-appeared-after-capture-start")
    if binding_ready_ns is None:
        flags.append("binding-missing")
    elif cgroup_first_seen_ns is not None and binding_ready_ns > cgroup_first_seen_ns:
        flags.append("binding-after-cgroup-seen")
    early = [clock for clock in events if binding_ready_ns is None or clock < binding_ready_ns]
    if early and "binding-after-cgroup-seen" not in flags and "binding-missing" not in flags:
        flags.append("unbound-event-witnessed")
    return dict(capture_started_boottime_ns=capture_started_ns,
                cgroup_first_seen_boottime_ns=cgroup_first_seen_ns,
                binding_ready_boottime_ns=binding_ready_ns, flags=flags,
                first_unbound_event_boottime_ns=min(early, default=None),
                unbound_event_status=("witnessed" if early else "no-event-witness-in-gap" if flags else "no-gap"))


def contain_steps(job: str, accounting: Iterable[str]) -> dict:
    """Audit the fixed single-step canary and project extern as scheduler input."""
    steps = {}
    for row in accounting:
        identity, state, exit_code, nodes, start, end, elapsed = row.split("|")
        observed_job, _, step = identity.partition(".")
        if observed_job != job or step in steps or state != "COMPLETED" or exit_code != "0:0":
            raise ValueError(f"{identity}: invalid successful canary accounting")
        steps[step] = dict(job=job, step=step, state=state, exit_code=exit_code,
                          nodes=nodes, start=start, end=end, elapsed_seconds=int(elapsed))
    if set(steps) != {"", "batch", "extern", "0"}:
        raise ValueError("the canary requires only the batch, extern and .0 steps")
    return dict(v2_inputs=[dict(steps["extern"], kind="slurm_extern_step", included_in_workload_timing=False)],
                scientific_step=steps["0"])


def audit_job_bindings(expected: dict[str, set[str]], checks: dict[str, dict[str, dict]]) -> dict:
    """Audit the independent scheduler job/host inventory before accepting a run."""
    if not expected or any(not hosts for hosts in expected.values()):
        raise ValueError("an independent job and allocated-host inventory is required")
    failures = []
    flagged = []
    actual = {(job, host) for job, by_host in checks.items() for host in by_host}
    required = {(job, host) for job, hosts in expected.items() for host in hosts}
    for job, host in sorted(actual - required):
        failures.append(dict(job=job, host=host, reason="unassigned-binding"))
    for job, host in sorted(required):
        receipt = checks.get(job, {}).get(host)
        if not receipt:
            failures.append(dict(job=job, host=host, reason="missing-binding-coverage"))
            continue
        if receipt["flags"]:
            flagged.append(dict(job=job, host=host, **receipt))
        if receipt["first_unbound_event_boottime_ns"] is not None:
            failures.append(dict(job=job, host=host, reason="unbound-event-witnessed"))
        elif receipt["binding_ready_boottime_ns"] is None:
            failures.append(dict(job=job, host=host, reason="binding-not-ready"))
        elif "cgroup-appeared-after-capture-start" in receipt["flags"]:
            failures.append(dict(job=job, host=host, reason="late-cgroup-creation"))
    return dict(accepted=not failures, failures=failures, flagged=flagged)


def matches_submission_role(role: str, scheduler: dict, *, first_worker: str, parent_job: str | None = None) -> bool:
    """Check the preregistered issuer and dependency for the scenario job."""
    if role == "child":
        return (parent_job is not None and scheduler["host"] == first_worker
                and scheduler["dependency"] == f"afterok:{parent_job}")
    if role not in {"cache", "members", "parent"}:
        raise ValueError(f"unrecognized scenario job role: {role}")
    return scheduler["host"] == "white-lion-login" and scheduler["dependency"] is None
