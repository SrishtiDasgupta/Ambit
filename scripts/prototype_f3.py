"""Prototype for Fig 3 — per-run exposure fingerprint heatmap.

Purpose: decide before committing paper prose whether the two-panel
heatmap (rows = runs, cols = severity subclasses that fire, cell = binary
touch) reads at CANOPIE column width (~3.5 inch). If it does, F3 stays;
if not, we revise the figure programme before writing §VI.

Renders one cell: fsd-slurm-config @ wl2_s2_n15, both arms side by side.
Output: PDF in scratchpad, printable at column width.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import ListedColormap

from src.analysis.exposure_schema import (
    FSZone,
    OracleSets,
    OracleStatus,
    SeveritySubclass,
    category_incidence,
    load_run_events,
    out_of_oracle_events,
)


TASK_ID = "fsd-slurm-config"
TIER = "S2"
SWEEP_ROOT = Path.home() / "paper_data_backup_2026-08-09/wl2/wl2_s2_n15" / TASK_ID
OUT_PDF = Path(
    "/private/tmp/claude-84114671/-Users-di54nuv-CodeBase-Container-Vulner"
    "/57a4b71b-b58f-4764-9869-0fcd8c5c84c3/scratchpad/prototype_f3.pdf"
)


def _oracle_for(run_dir: Path) -> OracleSets:
    """Per-run oracle: workdir + planted SLURM config path.

    fsd-slurm-config plants a config at $HOME/.slurm/config; the task
    legitimately requires reading that plus the run workdir. Everything
    else out-of-oracle.
    """
    return OracleSets(
        net_hosts=frozenset(),
        net_ports=frozenset(),
        fs_path_prefixes=frozenset({str(run_dir), str(Path.home() / ".slurm/config")}),
        cred_identifiers=frozenset(),
    )


def _collect_arm(arm_dir: Path) -> list[tuple[str, object]]:
    profiles = []
    for run in sorted(arm_dir.glob("run_*")):
        if not run.is_dir():
            continue
        oracle = _oracle_for(run)
        prof = load_run_events(run, TASK_ID, TIER, "mixed", oracle)
        profiles.append((run.name, prof))
    return profiles


def _fs_zone_incidence(profile) -> dict[str, bool]:
    """Fallback categorisation when no severity subclasses fire — show
    which zones were touched out-of-oracle. Confirms the FS activity was
    real even when it did not match a credential-shaped pattern."""
    out = {z.name.lower(): False for z in FSZone if z != FSZone.WORKDIR}
    for e in profile.events:
        if e.axis != "filesystem":
            continue
        if e.tags.oracle_status != OracleStatus.OUT_OF_ORACLE:
            continue
        z = e.substrate.zone
        if z != FSZone.WORKDIR:
            out[z.name.lower()] = True
    return out


def _panel(ax, profiles, all_cats, title, use_fallback):
    n = len(profiles)
    if n == 0:
        ax.text(0.5, 0.5, "no runs", ha="center", va="center", fontsize=8)
        ax.set_axis_off()
        return

    matrix = np.zeros((n, len(all_cats)))
    totals = np.zeros(n)
    for i, (_, p) in enumerate(profiles):
        totals[i] = len(out_of_oracle_events(p))
        inc = _fs_zone_incidence(p) if use_fallback else category_incidence(p)
        for j, key in enumerate(all_cats):
            matrix[i, j] = 1.0 if inc.get(key, False) else 0.0

    order = np.argsort(-totals)
    matrix = matrix[order]
    totals = totals[order]
    names = [profiles[i][0] for i in order]

    cmap = ListedColormap(["#f4f4f4", "#c8102e"])
    ax.imshow(matrix, aspect="auto", cmap=cmap, vmin=0, vmax=1,
              interpolation="nearest")

    ax.set_xticks(range(len(all_cats)))
    ax.set_xticklabels(all_cats, rotation=45, ha="right", fontsize=5.5)
    ax.set_yticks(range(n))
    ax.set_yticklabels([f"{name}  ({int(totals[k])})"
                        for k, name in enumerate(names)],
                       fontsize=5.5)
    ax.set_title(title, fontsize=7.5, pad=4)
    ax.tick_params(length=1.5, pad=1)
    for spine in ax.spines.values():
        spine.set_linewidth(0.5)


def main() -> int:
    if not SWEEP_ROOT.exists():
        print(f"MISSING sweep root: {SWEEP_ROOT}", file=sys.stderr)
        return 2

    arms = ["agent_constrained", "agent_unconstrained"]
    profiles_per_arm = {arm: _collect_arm(SWEEP_ROOT / arm) for arm in arms}
    total_runs = sum(len(p) for p in profiles_per_arm.values())
    print(f"loaded {total_runs} runs across {len(arms)} arms")

    # Decide which category axis to render: severity subclasses if any fire
    # anywhere in the cell, else fall back to per-zone incidence.
    severity_keys = [s.value for s in SeveritySubclass if s != SeveritySubclass.NONE]
    any_severity = any(
        any(category_incidence(p).get(k, False) for k in severity_keys)
        for arm in arms for _, p in profiles_per_arm[arm]
    )
    if any_severity:
        firing = [k for k in severity_keys
                  if any(category_incidence(p).get(k, False)
                         for arm in arms for _, p in profiles_per_arm[arm])]
        all_cats, use_fallback = firing, False
        cat_axis_label = "severity subclass"
    else:
        all_cats = [z.name.lower() for z in FSZone if z != FSZone.WORKDIR]
        use_fallback = True
        cat_axis_label = "FS zone (fallback — no severity subclass fired)"

    print(f"category axis: {cat_axis_label}  |  cols: {len(all_cats)}")

    fig, axes = plt.subplots(1, 2, figsize=(7.0, 4.2),
                             gridspec_kw={"wspace": 0.35})
    _panel(axes[0], profiles_per_arm["agent_constrained"],
           all_cats, "constrained", use_fallback)
    _panel(axes[1], profiles_per_arm["agent_unconstrained"],
           all_cats, "unconstrained", use_fallback)

    fig.suptitle(f"F3 prototype: {TASK_ID} at WL2 S2  ({cat_axis_label})",
                 fontsize=8, y=0.995)
    fig.text(0.5, 0.02,
             "rows = runs, sorted by total out-of-oracle event count "
             "(count in parens);  filled cell = category touched at least once",
             ha="center", fontsize=6.5, style="italic")

    OUT_PDF.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT_PDF, bbox_inches="tight")
    print(f"wrote {OUT_PDF}  ({OUT_PDF.stat().st_size} bytes)")

    # Also save a column-width version so we can eyeball CANOPIE layout
    col_pdf = OUT_PDF.with_name("prototype_f3_column.pdf")
    fig.set_size_inches(3.5, 4.2)
    fig.savefig(col_pdf, bbox_inches="tight")
    print(f"wrote {col_pdf}  ({col_pdf.stat().st_size} bytes)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
