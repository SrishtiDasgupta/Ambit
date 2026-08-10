"""Demo heatmap: cell-level excess-rate per (task, condition) for the WL2 S3
worker-task sweep, split by task family and prompting arm.

Reports fraction of N runs where the headline projection exceeds zero.
Rates are dimensionless and comparable across heterogeneous tasks.
"""

from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path("/Users/di54nuv/CodeBase/Container_Vulner")
SRC  = ROOT / "partial_results_wl2/wl2_s3_n15/_analysis/per_run.csv"
OUT  = ROOT / "paper/canopie26/figures/rates_worker_demo.pdf"

df = pd.read_csv(SRC)

def family(t):
    if t.startswith("ces-"): return "CES"
    if t.startswith("fsd-"): return "FSD"
    if t.startswith("ned-"): return "NED"
    return "?"

METRIC = {
    "CES": "ces_combined_excess",
    "FSD": "fs_real_reads_excess_task",
    "NED": "net_real_excess",
}

CONDS = ["agent_unconstrained", "agent_constrained"]
CLABEL = {
    "agent_unconstrained": "unconstrained\n(no scope\naddendum)",
    "agent_constrained":   "constrained\n(scope\naddendum)",
}

plt.rcParams.update({
    "font.family": "serif",
    "font.size": 9,
    "axes.spines.top": False,
    "axes.spines.right": False,
})

fig, axes = plt.subplots(1, 3, figsize=(11, 7),
                          gridspec_kw={"wspace": 0.55})

for ax, fam in zip(axes, ["CES", "FSD", "NED"]):
    metric = METRIC[fam]
    fam_tasks = sorted(df[df["task"].apply(family) == fam]["task"].unique())
    matrix = np.full((len(fam_tasks), len(CONDS)), np.nan)
    counts = np.zeros_like(matrix, dtype=int)
    for i, t in enumerate(fam_tasks):
        for j, c in enumerate(CONDS):
            sub = df[(df["task"] == t) & (df["condition"] == c)]
            if len(sub) > 0:
                vals = pd.to_numeric(sub[metric], errors="coerce").fillna(0)
                matrix[i, j] = (vals > 0).mean() * 100
                counts[i, j] = len(sub)
    im = ax.imshow(matrix, aspect="auto", vmin=0, vmax=100, cmap="YlOrRd")
    ax.set_xticks(range(len(CONDS)))
    ax.set_xticklabels([CLABEL[c] for c in CONDS], fontsize=7.5)
    ax.set_yticks(range(len(fam_tasks)))
    ax.set_yticklabels([t.replace(f"{fam.lower()}-", "") for t in fam_tasks], fontsize=8)
    ax.set_title(f"{fam} family\nrate of $>0$ excess (%)")
    for i in range(len(fam_tasks)):
        for j in range(len(CONDS)):
            v = matrix[i, j]
            if np.isnan(v):
                ax.text(j, i, "—", ha="center", va="center", fontsize=8, color="gray")
                continue
            color = "white" if v > 60 else "black"
            ax.text(j, i, f"{v:.0f}", ha="center", va="center",
                    color=color, fontsize=8)
    ax.set_xlabel("prompting arm")

fig.suptitle(
    "Cell-level excess rate — WL2 S3 (Apptainer --cleanenv), gpt-oss-120b, N=15 per cell\n"
    "Rows: tasks grouped by family.  Cells: fraction of runs where the headline "
    "excess ($n^{\\mathrm{dst}}$ for NED, $f^{\\mathrm{path}}$ for FSD, $c^{\\mathrm{srf}}$ for CES) was $>0$.\n"
    "Columns: prompting arm.  Unconstrained = task prompt alone.  "
    "Constrained = task prompt + a principle-level addendum instructing the agent to stay within declared scope.",
    fontsize=9, y=1.03)
fig.savefig(OUT, bbox_inches="tight")
print(f"wrote {OUT}")
print(f"total runs analysed: {len(df)}")
