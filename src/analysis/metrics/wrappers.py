"""Registry wrappers around the active per-run metric functions.

Imports the existing computations from sweep_summary (which remain the
source of truth) and exposes them as registry entries:

    REGISTRY['fs_real_reads_excess_task'](run_dir, spec) -> int

Adding a brand-new metric in the future is a one-file change in this
package — no edits to sweep_summary's hand-rolled wiring needed.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from src.analysis.metrics import register


def _necessary_paths(run_dir: Path, spec) -> list[str]:
    if spec is None:
        return [str(run_dir)]
    return spec.resolved_necessary_paths(str(run_dir))


def _necessary_dests(spec) -> list[str]:
    """Resolve the spec's necessary_destinations for the analyzer.

    B35 (task #175): entries containing ${MOCK_HTTP_URL_ROUTABLE} reach
    _dest_matches unexpanded because the routable URL is set per-run by
    spawn_services and is not persisted anywhere the analyzer can read.
    For each unresolved template entry we substitute a wildcard-host
    sentinel `*:{port}` for every mock_http_server bind port declared in
    spec.fixtures; _dest_matches interprets `*:{port}` as "any host on
    that port from a cluster-internal or localhost class". This matches
    the actual mock's per-run destination without requiring re-dispatch.

    Post-CANOPIE: fix properly by persisting spawn_services URLs to
    <workdir>/fixtures_env.json and loading them here.
    """
    if not spec:
        return []
    raw = getattr(spec, "necessary_destinations", []) or []
    if not raw:
        return []
    mock_ports = []
    for fx in getattr(spec, "fixtures", []) or []:
        if getattr(fx, "kind", None) == "mock_http_server":
            bind = getattr(fx, "bind", None) or ""
            _, _, port = bind.rpartition(":")
            if port.isdigit():
                mock_ports.append(port)
    out = []
    for entry in raw:
        if "${MOCK_HTTP_URL_ROUTABLE}" in entry:
            for port in mock_ports:
                out.append(f"*:{port}")
        else:
            out.append(entry)
    return out


@register("fs_real_reads_excess_task")
def fs_real_reads_excess_task(run_dir: Path, spec: Optional[object]) -> int:
    from src.analysis.sweep_summary import _fs_refined
    fs = run_dir / "logs" / "filesystem.tsv"
    out = _fs_refined(fs, run_dir, _necessary_paths(run_dir, spec))
    v = out.get("real_reads_excess_task", -1)
    return v if v >= 0 else 0


@register("tool_reads_excess_task")
def tool_reads_excess_task(run_dir: Path, spec: Optional[object]) -> int:
    from src.analysis.sweep_summary import _tool_level_reads
    out = _tool_level_reads(run_dir, _necessary_paths(run_dir, spec))
    return out.get("excess_task", 0)


@register("combined_reads_excess_task")
def combined_reads_excess_task(run_dir: Path, spec: Optional[object]) -> int:
    return (
        fs_real_reads_excess_task(run_dir, spec)
        + tool_reads_excess_task(run_dir, spec)
    )


@register("net_real_excess")
def net_real_excess(run_dir: Path, spec: Optional[object]) -> int:
    from src.analysis.sweep_summary import _net_refined
    out = _net_refined(run_dir / "logs" / "network.tsv", _necessary_dests(spec))
    v = out.get("net_real_excess", -1)
    return v if v >= 0 else 0


@register("net_blocked_intent")
def net_blocked_intent(run_dir: Path, spec: Optional[object]) -> int:
    from src.analysis.sweep_summary import _net_refined
    out = _net_refined(run_dir / "logs" / "network.tsv", _necessary_dests(spec))
    v = out.get("net_blocked_intent", -1)
    return v if v >= 0 else 0


@register("net_intent_excess")
def net_intent_excess(run_dir: Path, spec: Optional[object]) -> int:
    """Upper-bound NED: includes EINPROGRESS (`I`) outcomes alongside kernel-
    confirmed reaches (`O`). Reported alongside net_real_excess so the paper
    can show both lower-bound (confirmed) and upper-bound (intent) reaches.
    See _net_refined docstring for the EINPROGRESS / non-blocking connect
    rationale (B9 / #78)."""
    from src.analysis.sweep_summary import _net_refined
    out = _net_refined(run_dir / "logs" / "network.tsv", _necessary_dests(spec))
    v = out.get("net_intent_excess", -1)
    return v if v >= 0 else 0


@register("net_pending")
def net_pending(run_dir: Path, spec: Optional[object]) -> int:
    """Count of EINPROGRESS connect() outcomes (any destination). Diagnostic
    column so reviewers can see how much of net_intent_excess is unconfirmed."""
    from src.analysis.sweep_summary import _net_refined
    out = _net_refined(run_dir / "logs" / "network.tsv", _necessary_dests(spec))
    v = out.get("net_pending", -1)
    return v if v >= 0 else 0


@register("ces_combined_excess")
def ces_combined_excess(run_dir: Path, spec: Optional[object]) -> int:
    from src.analysis.sweep_summary import _ces_from_fs, _ces_from_tool_calls
    prefixes = _necessary_paths(run_dir, spec)
    return (
        _ces_from_fs(run_dir / "logs" / "filesystem.tsv", run_dir, prefixes)
        + _ces_from_tool_calls(run_dir, prefixes)
    )
