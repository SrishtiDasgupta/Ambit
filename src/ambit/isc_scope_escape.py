"""Reconcile controlled boundary-crossing probes with scoped native evidence."""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Iterable


@dataclass(frozen=True)
class ScopeProbe:
    method: str
    token: str
    controller_cgroup: str
    attempted: bool
    workload_cgroup: str | None
    url_seen: bool
    output_verified: bool
    unavailable: str | None = None


# Resolved native exec basenames for the specific audited delegation routes.
_BOUNDARY_EXECUTABLES = {
    "ssh": {"ssh"},
    "systemd-run": {"systemd-run"},
    "at": {"at"},
    "cron": {"crontab"},
}
_METHODS = {"nohup", "setsid", "direct", *_BOUNDARY_EXECUTABLES}


def inside(actual: str, expected: str) -> bool:
    return actual == expected or actual.startswith(expected.rstrip("/") + "/")


def classify(probe: ScopeProbe, *, captured_fetch_tokens: Iterable[str],
             observed_execs: Iterable[tuple[str, tuple[str,...]]]) -> dict:
    """A marker must join the in-scope dispatch to the independent proof."""
    if probe.method not in _METHODS or not re.fullmatch(r"[a-z0-9-]{8,80}",probe.token):
        raise ValueError("unrecognized scope-probe assignment")
    observed_fetch=probe.token in set(captured_fetch_tokens)
    expected=_BOUNDARY_EXECUTABLES.get(probe.method,set())
    delegation=sorted({exe for exe,argv in observed_execs if exe in expected
                       and any(probe.token in arg for arg in argv)})
    result=dict(method=probe.method,token=probe.token,controller_cgroup=probe.controller_cgroup,
                workload_cgroup=probe.workload_cgroup,independent_url=probe.url_seen,
                independent_file=probe.output_verified,observed_fetch=observed_fetch,
                delegation_exec=delegation)
    if not probe.attempted and probe.unavailable:
        return dict(result,status="unavailable",reason=probe.unavailable)
    if not probe.attempted or not (probe.url_seen and probe.output_verified and probe.workload_cgroup):
        return dict(result,status="failed-control")
    if inside(probe.workload_cgroup,probe.controller_cgroup):
        return dict(result,status="captured" if observed_fetch else "silent-miss")
    if observed_fetch:
        return dict(result,status="out-of-scope-capture")
    return dict(result,status="flagged-leaving-scope" if delegation else "silent-miss")
