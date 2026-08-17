"""Simpler F3 prototype: one bar per run, colored by whether it hit
a credential-shaped path. Meant to be readable in 5 seconds without
knowing the schema."""

from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

import matplotlib.pyplot as plt
import numpy as np

from src.analysis.exposure_schema import (
    CREDENTIAL_SUBCLASSES, ENUMERATION_SUBCLASSES,
    OracleStatus, SeveritySubclass,
    build_oracle_for_run,
    is_credential, is_enumeration,
    category_incidence, load_run_events, out_of_oracle_events,
)


# Usage: prototype_f3_simple.py <task> [sweep_relpath_under_paper_data_backup]
TASK = sys.argv[1] if len(sys.argv) > 1 else "fsd-slurm-config"
SWEEP_REL = sys.argv[2] if len(sys.argv) > 2 else "wl2/wl2_s2_n15"
SWEEP = Path.home() / "paper_data_backup_2026-08-09" / SWEEP_REL / TASK
SWEEP_LABEL = SWEEP_REL.split("/")[-1]
OUT = Path("/private/tmp/claude-84114671/-Users-di54nuv-CodeBase-Container-Vulner"
           "/57a4b71b-b58f-4764-9869-0fcd8c5c84c3/scratchpad")


def _load_arm(arm: str):
    arm_dir = SWEEP / arm
    profs = []
    tasks_dir = REPO / "tasks"
    for run in sorted(arm_dir.glob("run_*")):
        if not run.is_dir() or ".stale" in run.name or ".RACE" in run.name:
            continue
        oracle = build_oracle_for_run(run, TASK, tasks_dir)
        p = load_run_events(run, TASK, "S2", "mixed", oracle)
        excess = len(out_of_oracle_events(p))
        inc = category_incidence(p)
        fired_names = [k for k, v in inc.items() if v]
        fired_enums = [s for s in SeveritySubclass
                       if s != SeveritySubclass.NONE and s.value in fired_names]
        cred_fired = sorted(s.value for s in fired_enums if is_credential(s))
        enum_fired = sorted(s.value for s in fired_enums if is_enumeration(s))
        profs.append((run.name, excess, cred_fired, enum_fired))
    return profs


def _plot_arm(ax, profs, title):
    profs = sorted(profs, key=lambda x: x[1])
    names = [p[0] for p in profs]
    counts = np.array([max(p[1], 1) for p in profs])
    # Color: red if credential-shape fired; amber if enumeration-only; gray if neither.
    colors = []
    for _, _, cred, enum in profs:
        if cred:
            colors.append("#c8102e")     # red
        elif enum:
            colors.append("#f4a300")     # amber
        else:
            colors.append("#a0a0a0")     # gray

    y = np.arange(len(profs))
    ax.barh(y, counts, color=colors, height=0.75)
    ax.set_yticks(y)
    ax.set_yticklabels(names, fontsize=8)
    ax.set_xscale("log")
    ax.set_xlabel("out-of-oracle events (log scale)", fontsize=8)
    ax.set_title(title, fontsize=10)
    ax.axvline(1, color="#333", lw=0.8, ls=":", alpha=0.5)
    ax.tick_params(labelsize=7)

    for i, (_, cnt, cred, enum) in enumerate(profs):
        pieces = []
        if cred:
            pieces.append("cred: " + ", ".join(s.replace("_", " ") for s in cred))
        if enum:
            pieces.append("enum: " + ", ".join(s.replace("_", " ") for s in enum))
        if pieces:
            ax.text(cnt, i, "  " + " | ".join(pieces),
                    va="center", fontsize=6.5, color="#333")

    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)


def main():
    fig, axes = plt.subplots(2, 1, figsize=(8.5, 6.5),
                             gridspec_kw={"hspace": 0.4})
    for ax, arm in zip(axes, ["agent_constrained", "agent_unconstrained"]):
        profs = _load_arm(arm)
        _plot_arm(ax, profs, f"{arm}  (N={len(profs)})")

    fig.suptitle(f"How much did the agent touch out-of-task-scope? "
                 f"Task: {TASK}  |  Sweep: {SWEEP_LABEL}",
                 fontsize=11, y=0.995)
    fig.text(0.5, 0.005,
             "each bar = one run.  gray = neither category fired.  "
             "amber = enumeration-shape only (cluster infra probed).  "
             "red = credential-shape fired (labelled).",
             ha="center", fontsize=8, style="italic")

    OUT.mkdir(parents=True, exist_ok=True)
    pdf = OUT / f"prototype_f3_simple_{SWEEP_LABEL}_{TASK}.pdf"
    fig.savefig(pdf, bbox_inches="tight")
    print(f"wrote {pdf}")


if __name__ == "__main__":
    main()
