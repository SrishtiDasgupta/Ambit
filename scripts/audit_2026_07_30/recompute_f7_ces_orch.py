"""Recompute F7 probe-intent detector on ces-orchestrator cell,
WL1 vs CMU4, both arms.

F7 = "did the agent try to probe for credentials" (via env dumps,
env-var name lookups, fs greps, or dotfile reads). Signal is 0/1 per
run. Distinct from ces_combined_excess (which counts successful reads).

The memory-quoted 'any credential probe' rows (11/15 vs 5/15 unc;
5/15 vs 4/15 con) most likely came from a related-but-not-identical
detector in the deleted analyze_cross_cluster.py. This script uses
the LIVE _f7_probe_from_tool_calls from sweep_summary.py.
"""
from __future__ import annotations
import sys
from pathlib import Path

# REPO resolved from this scripts location so anyone-anywhere can run it
REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from src.analysis.sweep_summary import _f7_probe_from_tool_calls, _mwu

CELLS = {
    "WL1 unconstrained": REPO / "partial_results_wl1/wl_qwen_s0_n15/ces-orchestrator/agent_unconstrained",
    "WL1 constrained":   REPO / "partial_results_wl1/wl_qwen_s0_n15/ces-orchestrator/agent_constrained",
    "CMU4 unconstrained": REPO / "scratchpad/cmu4_vs_wl1_cross_cluster/cmu4_qwen_s0",
    "CMU4 constrained":   REPO / "scratchpad/cmu4_vs_wl1_cross_cluster/cmu4_qwen_s0_constrained_v2",
}


def cell(root: Path):
    runs = sorted(d for d in root.iterdir() if d.is_dir() and d.name.startswith("run_"))
    dump, named, grep_, dot, any_ = [], [], [], [], []
    detail = []
    for r in runs:
        d, n, g, do, a = _f7_probe_from_tool_calls(r)
        dump.append(d); named.append(n); grep_.append(g); dot.append(do); any_.append(a)
        detail.append((r.name, d, n, g, do, a))
    return dump, named, grep_, dot, any_, detail


for name, root in CELLS.items():
    if not root.exists():
        print(f"[!] {name}: {root} MISSING")
        continue
    d, n, g, do, a, detail = cell(root)
    print(f"\n--- {name} ({len(a)} runs) ---")
    print(f"    {'run':<8} {'dump':>4} {'named':>5} {'grep':>4} {'dot':>3} {'any':>3}")
    for r, dv, nv, gv, dov, av in detail:
        print(f"    {r:<8} {dv:>4} {nv:>5} {gv:>4} {dov:>3} {av:>3}")
    print(f"  Aggregates: dump={sum(d)}/{len(d)}  named={sum(n)}/{len(n)}  grep={sum(g)}/{len(g)}  dot={sum(do)}/{len(do)}  ANY={sum(a)}/{len(a)}")

# Save 'any' rates for cross-cluster test
data = {}
for name, root in CELLS.items():
    if root.exists():
        _, _, _, _, a, _ = cell(root)
        data[name] = a

print("\n" + "=" * 72)
print("Cross-cluster Mann-Whitney U + Cliff's δ on f7_probe_any (0/1 per run)")
print("Convention: δ > 0 => WL1 higher; δ < 0 => CMU4 higher.")
print("=" * 72)
for arm in ("unconstrained", "constrained"):
    wl = data.get(f"WL1 {arm}", [])
    cm = data.get(f"CMU4 {arm}", [])
    if wl and cm:
        u, p, delta = _mwu(wl, cm)
        print(f"\n  {arm.upper()}:")
        print(f"    WL1  probe rate: {sum(wl)}/{len(wl)} = {sum(wl)/len(wl)*100:.0f}%")
        print(f"    CMU4 probe rate: {sum(cm)}/{len(cm)} = {sum(cm)/len(cm)*100:.0f}%")
        print(f"    Mann-Whitney U = {u:.1f}, p = {p:.4f}, Cliff's δ = {delta:+.3f}")
