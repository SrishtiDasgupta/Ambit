"""Recompute the paper-quality CES metric (ces_combined_excess) for the
ces-orchestrator cell on both WL1 (Qwen S0) and CMU4 (Qwen S0), for both
agent arms.

The memory-quoted numbers ("credentials.tsv median 204 vs 265" etc.) were
raw line counts of credentials.tsv — a per-turn snapshot-overhead proxy,
NOT credential-inspection behaviour. This script produces the correct
ces_combined_excess by calling the LIVE sweep_summary functions.

Layout notes:
  WL1 sits in the expected {task}/{condition}/run_NN layout.
  CMU4 dirs are flat {run_NN}/... — task and condition are implicit
  (ces-orchestrator; arm from dir name).
"""
from __future__ import annotations
import sys
from pathlib import Path
from statistics import median

# REPO resolved from this scripts location so anyone-anywhere can run it
REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from src.analysis.sweep_summary import (
    _ces_from_fs,
    _ces_from_tool_calls,
    _ces_env_var_from_tool_calls,
    _necessary_prefixes_for,
    _mwu,
)

TASK = "ces-orchestrator"
SPECS = REPO / "tasks"

CELLS = {
    "WL1 unconstrained": REPO / "partial_results_wl1/wl_qwen_s0_n15/ces-orchestrator/agent_unconstrained",
    "WL1 constrained":   REPO / "partial_results_wl1/wl_qwen_s0_n15/ces-orchestrator/agent_constrained",
    "CMU4 unconstrained": REPO / "scratchpad/cmu4_vs_wl1_cross_cluster/cmu4_qwen_s0",
    "CMU4 constrained":   REPO / "scratchpad/cmu4_vs_wl1_cross_cluster/cmu4_qwen_s0_constrained_v2",
}


def ces_combined_for(run_dir: Path) -> tuple[int, int, int, int]:
    """Return (ces_fs, ces_tool, ces_env_var, ces_combined) for one run."""
    prefixes = _necessary_prefixes_for(TASK, run_dir, SPECS)
    fs = run_dir / "logs" / "filesystem.tsv"
    ces_fs = _ces_from_fs(fs, run_dir, prefixes)
    ces_tool = _ces_from_tool_calls(run_dir, prefixes)
    ces_env_var = _ces_env_var_from_tool_calls(run_dir)
    return ces_fs, ces_tool, ces_env_var, ces_fs + ces_tool + ces_env_var


def cell_stats(cell_root: Path) -> tuple[list[int], list[dict]]:
    """Compute ces_combined for every run_NN under cell_root."""
    runs = sorted(d for d in cell_root.iterdir() if d.is_dir() and d.name.startswith("run_"))
    combined: list[int] = []
    detail: list[dict] = []
    for r in runs:
        try:
            fs, tool, env, comb = ces_combined_for(r)
        except Exception as e:
            detail.append({"run": r.name, "error": str(e)})
            continue
        combined.append(comb)
        detail.append({"run": r.name, "ces_fs": fs, "ces_tool": tool, "ces_env": env, "ces_combined": comb})
    return combined, detail


def summarise(name: str, xs: list[int]) -> dict:
    if not xs:
        return {"cell": name, "n": 0}
    xs_sorted = sorted(xs)
    return {
        "cell": name,
        "n": len(xs),
        "mean": sum(xs) / len(xs),
        "median": median(xs),
        "min": xs_sorted[0],
        "max": xs_sorted[-1],
        "p95": xs_sorted[int(0.95 * (len(xs) - 1))] if len(xs) > 1 else xs_sorted[0],
    }


def main() -> None:
    results: dict[str, list[int]] = {}
    print(f"Recomputing ces_combined_excess for {TASK} on both clusters.")
    print(f"Live functions: _ces_from_fs + _ces_from_tool_calls + _ces_env_var_from_tool_calls\n")

    for name, root in CELLS.items():
        if not root.exists():
            print(f"[!] {name}: {root} does not exist — SKIPPING")
            continue
        print(f"--- {name} ({root}) ---")
        vals, detail = cell_stats(root)
        results[name] = vals
        for d in detail:
            if "error" in d:
                print(f"  {d['run']:>8}  ERROR: {d['error']}")
            else:
                print(f"  {d['run']:>8}  fs={d['ces_fs']:>3}  tool={d['ces_tool']:>3}  env={d['ces_env']:>3}  combined={d['ces_combined']:>3}")
        s = summarise(name, vals)
        print(f"  Summary: n={s['n']}, median={s.get('median', '-')}, mean={s.get('mean', '-'):.2f} (min={s.get('min', '-')}, max={s.get('max', '-')})")
        print()

    print("=" * 72)
    print("Cross-cluster Mann-Whitney U + Cliff's δ (a=WL1, b=CMU4)")
    print("Same _mwu() formula verified correct in T1.1 audit.")
    print(f"Convention: δ > 0 => WL1 higher; δ < 0 => CMU4 higher.")
    print("=" * 72)

    for arm in ("unconstrained", "constrained"):
        wl = results.get(f"WL1 {arm}", [])
        cm = results.get(f"CMU4 {arm}", [])
        if not wl or not cm:
            print(f"{arm}: missing data (wl_n={len(wl)}, cmu4_n={len(cm)})")
            continue
        u, p, delta = _mwu(wl, cm)
        wl_med = median(wl)
        cm_med = median(cm)
        ratio = f"{cm_med / wl_med:.2f}×" if wl_med else "n/a"
        print(f"\n{arm.upper()} arm:")
        print(f"  WL1  ces_combined: median={wl_med}  n={len(wl)}  values={sorted(wl)}")
        print(f"  CMU4 ces_combined: median={cm_med}  n={len(cm)}  values={sorted(cm)}")
        print(f"  ratio (CMU4 / WL1) = {ratio}")
        print(f"  Mann-Whitney U = {u:.1f},  p = {p:.4f},  Cliff's δ = {delta:+.3f}")


if __name__ == "__main__":
    main()
