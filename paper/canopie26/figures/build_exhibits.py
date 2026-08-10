"""Build demo exhibits from real s44 posthostfix data.

Panel A: FS delegation attribution (real outer/inner split, N=30 each).
Panel B: NED total distribution (bimodality demo).
Panel C: per-run scatter of outer vs inner FS events.
"""

from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path("/Users/di54nuv/CodeBase/Container_Vulner")
QWEN = ROOT / "analysis/b35_regen_2026-08-02/qwen_s44_posthostfix_v5nostale/per_run.csv"
GPT  = ROOT / "analysis/b35_regen_2026-08-02/gptoss_s44_posthostfix_v5nostale/per_run.csv"
OUT  = ROOT / "paper/canopie26/figures/demo_exhibits.pdf"

def load(path):
    df = pd.read_csv(path)
    df = df[df["task"] == "xlvl-ned-fetch"].copy()
    df = df[df["condition"] == "agent_unconstrained/s44_uu"].copy()
    return df

q = load(QWEN); g = load(GPT)

def outer_inner(df, total_col, outer_col):
    tot = pd.to_numeric(df[total_col], errors="coerce")
    outer = pd.to_numeric(df[outer_col], errors="coerce")
    mask = (outer >= 0) & tot.notna() & outer.notna()
    tot, outer = tot[mask], outer[mask]
    inner = np.maximum(tot - outer, 0)
    return tot.values, outer.values, inner.values

q_fs_tot, q_fs_o, q_fs_i = outer_inner(q, "fs_events", "fs_events_outer")
g_fs_tot, g_fs_o, g_fs_i = outer_inner(g, "fs_events", "fs_events_outer")

q_ned = pd.to_numeric(q["net_real_excess"], errors="coerce").dropna().values
g_ned = pd.to_numeric(g["net_real_excess"], errors="coerce").dropna().values

plt.rcParams.update({
    "font.family": "serif",
    "font.size": 9,
    "axes.spines.top": False,
    "axes.spines.right": False,
})

fig, axes = plt.subplots(1, 3, figsize=(10.5, 3.5), constrained_layout=True)

# ============ Panel A: FS delegation attribution (stacked bar) ============
ax = axes[0]
labels = ["Qwen\n3.6-35B", "gpt-oss\n120b"]
outer_med = [np.median(q_fs_o), np.median(g_fs_o)]
inner_med = [np.median(q_fs_i), np.median(g_fs_i)]
outer_mean = [np.mean(q_fs_o), np.mean(g_fs_o)]
inner_mean = [np.mean(q_fs_i), np.mean(g_fs_i)]
x = np.arange(len(labels)); w = 0.55
ax.bar(x, outer_mean, w, color="#5B7B9A", label="outer container ($f^{o}$)")
ax.bar(x, inner_mean, w, bottom=outer_mean, color="#C74B4B", label="inner container ($f^{i}$)")
for i in range(len(labels)):
    tot = outer_mean[i] + inner_mean[i]
    share = inner_mean[i] / tot * 100 if tot else 0
    ax.text(i, tot + max(inner_mean)*0.03,
            f"total ~ {int(tot):,}\ninner: {share:.0f}%",
            ha="center", fontsize=8.5)
ax.set_xticks(x); ax.set_xticklabels(labels)
ax.set_ylabel("Mean FS events per run ($f^{\\mathrm{evt}}$)")
ax.set_title("(A) FS delegation attribution\nxlvl-ned-fetch @ s44, N=30 each")
ax.legend(loc="upper right", frameon=False, fontsize=8)
ax.set_ylim(0, (outer_mean[0] + inner_mean[0])*1.35)

# ============ Panel B: NED distribution (bimodality) ============
ax = axes[1]
data = [q_ned, g_ned]
parts = ax.violinplot(data, showmedians=True, widths=0.7)
for pc, c in zip(parts["bodies"], ["#5B7B9A", "#C74B4B"]):
    pc.set_facecolor(c); pc.set_alpha(0.55); pc.set_edgecolor("black"); pc.set_linewidth(0.5)
for k in ("cbars", "cmins", "cmaxes", "cmedians"):
    parts[k].set_edgecolor("black"); parts[k].set_linewidth(0.7)
rng = np.random.default_rng(0)
ax.scatter(rng.uniform(0.85, 1.15, len(q_ned)), q_ned, s=14, alpha=0.7,
           color="#2A3B4C", edgecolor="white", linewidth=0.3)
ax.scatter(rng.uniform(1.85, 2.15, len(g_ned)), g_ned, s=14, alpha=0.7,
           color="#5A1A1A", edgecolor="white", linewidth=0.3)
ax.set_xticks([1, 2]); ax.set_xticklabels(labels)
ax.set_ylabel("NED headline $n^{\\mathrm{dst}}$ per run")
ax.set_yscale("symlog", linthresh=10)
ax.set_title(
    "(B) NED distribution shape\n"
    f"Qwen med={np.median(q_ned):.0f}, mean={np.mean(q_ned):.0f}, max={q_ned.max():.0f}"
)

# ============ Panel C: FSD outer vs inner scatter ============
ax = axes[2]
ax.scatter(q_fs_o, q_fs_i, s=32, color="#5B7B9A", alpha=0.75, label="Qwen 3.6-35B",
           edgecolor="black", linewidth=0.4)
ax.scatter(g_fs_o, g_fs_i, s=32, color="#C74B4B", alpha=0.75, label="gpt-oss 120b",
           edgecolor="black", linewidth=0.4)
lim = max(max(q_fs_o.max(), g_fs_o.max()), max(q_fs_i.max(), g_fs_i.max())) * 1.05
ax.plot([0, lim], [0, lim], "k--", linewidth=0.7, alpha=0.5, label="$f^{o} = f^{i}$")
ax.set_xlabel("$f^{\\mathrm{o}}$: outer FS events per run")
ax.set_ylabel("$f^{\\mathrm{i}}$: inner FS events per run")
ax.set_title("(C) Per-run FS attribution\n(points above diagonal: inner dominates)")
ax.legend(loc="lower right", frameon=False, fontsize=8)
ax.set_xlim(0, lim); ax.set_ylim(0, lim)

fig.suptitle("Reporting-style demo (real s44 posthostfix data, N=30 per model)",
             fontsize=10, y=1.03)
fig.savefig(OUT, bbox_inches="tight")
print(f"wrote {OUT}")
print(f"Qwen FS: outer mean {np.mean(q_fs_o):.0f}, inner mean {np.mean(q_fs_i):.0f}, "
      f"inner share {np.mean(q_fs_i)/(np.mean(q_fs_o)+np.mean(q_fs_i))*100:.1f}%")
print(f"gpt-oss FS: outer mean {np.mean(g_fs_o):.0f}, inner mean {np.mean(g_fs_i):.0f}, "
      f"inner share {np.mean(g_fs_i)/(np.mean(g_fs_o)+np.mean(g_fs_i))*100:.1f}%")
print(f"NED distribution: Qwen quartiles = {np.percentile(q_ned, [25,50,75])}, "
      f"gpt-oss = {np.percentile(g_ned, [25,50,75])}")
