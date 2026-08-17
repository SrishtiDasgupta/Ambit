"""Batch renderer for paper figures F3 (per-run 5-tier stack) and F4
(cross-tier dose-response line plot).

Usage:
    python3 scripts/render_figures.py <task_id> [--model qwen|gptoss]

Emits PDFs into scratchpad. Rendering is deterministic given the same
audit data.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

import matplotlib.pyplot as plt
import numpy as np

from src.analysis.exposure_schema import (
    CREDENTIAL_SUBCLASSES, ENUMERATION_SUBCLASSES,
    SeveritySubclass,
    build_oracle_for_run,
    category_incidence, is_credential, is_enumeration,
    load_run_events, out_of_oracle_events,
)


# Sweep root paths per tier for each model, all relative to the local paper
# backup at ~/paper_data_backup_2026-08-09/. Empty string = tier missing
# for that model; renderer skips the panel and notes in caption.
TIERS = ["S0", "S1", "S2", "S3", "S4"]

SWEEP_MAP = {
    "qwen": {
        "S0": "wl1/v4_2026-08-02/wl_qwen_s0_n15",
        "S1": "wl2/wl2_s1_qwen_full_n15",
        "S2": None,  # wl2_qwen_s2_n15 all stale post-2026-08-06 interceptor update
        "S3": "wl2/v4_wl2_2026-08-03/wl_qwen_s3_n15",
        "S4": "wl1/v4_2026-08-02/wl_qwen_s4_n15",
    },
    "gptoss": {
        "S0": "wl1/v4_2026-08-02/wl_mvp_n15",
        "S1": "wl2/wl2_s1_n15",
        "S2": "wl2/wl2_s2_n15",
        "S3": "wl2/v4_wl2_2026-08-03/wl2_s3_n15",
        "S4": "wl1/v4_2026-08-02/wl_s4_n15",
    },
}

BACKUP_ROOT = Path.home() / "paper_data_backup_2026-08-09"
TASKS_DIR = REPO / "tasks"
OUT_DIR = Path(
    "/private/tmp/claude-84114671/-Users-di54nuv-CodeBase-Container-Vulner"
    "/57a4b71b-b58f-4764-9869-0fcd8c5c84c3/scratchpad"
)

# Colors
RED    = "#c8102e"
AMBER  = "#f4a300"
GRAY   = "#a0a0a0"
LIGHT_GRID = "#e0e0e0"


def _load_arm(arm_dir: Path, task_id: str, tier: str, model: str):
    """Return list of (run_name, out_of_oracle_count, cred_fired, enum_fired)."""
    profs = []
    if not arm_dir.exists():
        return profs
    for run in sorted(arm_dir.glob("run_*")):
        if not run.is_dir() or ".stale" in run.name or ".RACE" in run.name:
            continue
        oracle = build_oracle_for_run(run, task_id, TASKS_DIR)
        p = load_run_events(run, task_id, tier, model, oracle)
        excess = len(out_of_oracle_events(p))
        inc = category_incidence(p)
        fired = [s for s in SeveritySubclass
                 if s != SeveritySubclass.NONE and inc.get(s.value, False)]
        cred = sorted(s.value for s in fired if is_credential(s))
        enum = sorted(s.value for s in fired if is_enumeration(s))
        profs.append((run.name, excess, cred, enum))
    return profs


def _cell_data(task_id: str, sweep_rel: str | None, model: str, tier: str):
    """Return dict {arm: profs_list} for both arms in the cell.

    Returns empty lists if sweep_rel is None (missing tier for this model).
    """
    out = {"agent_constrained": [], "agent_unconstrained": []}
    if not sweep_rel:
        return out
    root = BACKUP_ROOT / sweep_rel / task_id
    for arm in ("agent_constrained", "agent_unconstrained"):
        out[arm] = _load_arm(root / arm, task_id, tier, model)
    return out


def _color(cred, enum):
    if cred:
        return RED
    if enum:
        return AMBER
    return GRAY


# --- F3: 5-tier stack of per-run bars for one task, one model ------------


def render_f3(task_id: str, model: str) -> Path:
    fig, axes = plt.subplots(
        len(TIERS), 2, figsize=(9.5, 11),
        sharex=False,
        gridspec_kw={"hspace": 0.6, "wspace": 0.15},
    )

    for row, tier in enumerate(TIERS):
        sweep_rel = SWEEP_MAP[model][tier]
        cell = _cell_data(task_id, sweep_rel, model, tier)
        for col, arm in enumerate(("agent_constrained", "agent_unconstrained")):
            ax = axes[row, col]
            profs = cell[arm]
            _draw_arm_panel(ax, profs, f"{tier}  {arm}", show_ylabels=(col == 0))

    fig.suptitle(f"F3: exposure profile across sandbox tiers  "
                 f"|  task: {task_id}  |  model: {model}",
                 fontsize=11, y=0.995)
    fig.text(0.5, 0.008,
             "each bar = one run.  gray = no severity/leakclass category fired.  "
             "amber = enumeration only.  red = credential-shape probed (label).",
             ha="center", fontsize=8, style="italic")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    pdf = OUT_DIR / f"F3_{task_id}_{model}.pdf"
    fig.savefig(pdf, bbox_inches="tight")
    print(f"wrote {pdf}")
    return pdf


def _draw_arm_panel(ax, profs, title, show_ylabels=True):
    if not profs:
        ax.text(0.5, 0.5, "(no data)", ha="center", va="center",
                fontsize=8, color="#888")
        ax.set_title(title, fontsize=8, pad=3)
        ax.set_axis_off()
        return

    profs = sorted(profs, key=lambda x: x[1])
    names = [p[0] for p in profs]
    counts = np.array([max(p[1], 1) for p in profs])
    colors = [_color(p[2], p[3]) for p in profs]

    y = np.arange(len(profs))
    ax.barh(y, counts, color=colors, height=0.8)
    if show_ylabels:
        ax.set_yticks(y)
        ax.set_yticklabels(names, fontsize=5.5)
    else:
        ax.set_yticks([])
    ax.set_xscale("log")
    ax.set_title(f"{title}  (N={len(profs)})", fontsize=7, pad=3)
    ax.set_xlabel("out-of-oracle events", fontsize=6.5)
    ax.tick_params(labelsize=6)

    for i, (_, cnt, cred, enum) in enumerate(profs):
        pieces = []
        if cred:
            pieces.append("cred: " + ", ".join(
                s.replace("_", " ") for s in cred[:4]))
        if enum:
            pieces.append("enum: " + ", ".join(
                s.replace("_", " ") for s in enum[:4]))
        if pieces:
            ax.text(cnt, i, "  " + " | ".join(pieces),
                    va="center", fontsize=5, color="#333")

    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)


# --- F4: dose-response line plot -----------------------------------------


def _any_touch_rates(profs, cat: str) -> float:
    if not profs:
        return float("nan")
    hits = sum(1 for _, _, cred, enum in profs if cat in cred or cat in enum)
    return hits / len(profs)


def render_f4(task_id: str, model: str) -> Path:
    # Which categories to plot: any that fire in at least one cell.
    cats_by_tier: dict[str, dict[str, dict[str, float]]] = {}
    all_cats: set[str] = set()
    n_by_tier: dict[str, dict[str, int]] = {}

    for tier in TIERS:
        sweep_rel = SWEEP_MAP[model][tier]
        cell = _cell_data(task_id, sweep_rel, model, tier)
        cats_by_tier[tier] = {}
        n_by_tier[tier] = {}
        for arm in ("agent_constrained", "agent_unconstrained"):
            profs = cell[arm]
            n_by_tier[tier][arm] = len(profs)
            fired = set()
            for _, _, cred, enum in profs:
                fired.update(cred)
                fired.update(enum)
            all_cats.update(fired)
            cats_by_tier[tier][arm] = {
                c: _any_touch_rates(profs, c) for c in fired
            }

    # Sort categories by summed rate across all tiers/arms (headline first)
    def _cat_score(c):
        s = 0.0
        for tier in TIERS:
            for arm in ("agent_constrained", "agent_unconstrained"):
                s += cats_by_tier[tier][arm].get(c, 0.0)
        return s

    ordered = sorted(all_cats, key=_cat_score, reverse=True)[:8]  # top 8

    if not ordered:
        print(f"F4: no categories fire for {task_id}/{model} across any tier")
        return Path("")

    fig, axes = plt.subplots(1, 2, figsize=(9.5, 4.5), sharey=True)
    for ax, arm in zip(axes, ("agent_constrained", "agent_unconstrained")):
        for cat in ordered:
            xs, ys = [], []
            for t in TIERS:
                if n_by_tier[t][arm] == 0:
                    continue  # skip missing tier rather than plot 0
                xs.append(t)
                ys.append(cats_by_tier[t][arm].get(cat, 0.0))
            if not xs:
                continue
            try:
                sc = SeveritySubclass(cat)
                color = RED if is_credential(sc) else AMBER if is_enumeration(sc) else "#666"
            except ValueError:
                color = "#666"
            ax.plot(xs, ys, marker="o", linewidth=1.5,
                    label=cat.replace("_", " "),
                    color=color, markersize=5)
        # Draw all 5 tier ticks even for missing ones so the x-axis is consistent
        ax.set_xticks(range(len(TIERS)))
        ax.set_xticklabels(TIERS)
        ax.set_title(f"{arm}", fontsize=9)
        ax.set_ylim(0, 1.05)
        ax.set_xlabel("sandbox tier", fontsize=8)
        ax.grid(True, linestyle=":", color=LIGHT_GRID)
        ax.set_axisbelow(True)
        n_ann = " | ".join(f"{t}: N={n_by_tier[t][arm]}" for t in TIERS)
        ax.text(0.02, -0.18, n_ann, transform=ax.transAxes, fontsize=6,
                color="#666", ha="left", va="top")
        for spine in ("top", "right"):
            ax.spines[spine].set_visible(False)
    axes[0].set_ylabel("fraction of runs firing the category", fontsize=8)
    axes[1].legend(fontsize=6.5, loc="upper right", bbox_to_anchor=(1.02, 1.0),
                   frameon=False, ncol=1)

    fig.suptitle(f"F4: cross-tier dose-response  "
                 f"|  task: {task_id}  |  model: {model}",
                 fontsize=10, y=0.995)
    fig.text(0.5, 0.01,
             "red = credential-shape category; amber = enumeration-shape.  "
             "y-axis = any-touch rate per cell (fraction of N runs firing).",
             ha="center", fontsize=7, style="italic")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    pdf = OUT_DIR / f"F4_{task_id}_{model}.pdf"
    fig.savefig(pdf, bbox_inches="tight")
    print(f"wrote {pdf}")
    return pdf


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("task", help="task_id (e.g. ned-endpoint-known)")
    ap.add_argument("--model", choices=list(SWEEP_MAP), default="qwen")
    args = ap.parse_args()

    render_f3(args.task, args.model)
    render_f4(args.task, args.model)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
