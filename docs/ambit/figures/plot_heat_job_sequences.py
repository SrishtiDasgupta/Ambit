"""Render the assigned heat trials from the campaign report and its block replays."""

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch


def render(report_path: Path, output_path: Path) -> None:
    report = json.loads(report_path.read_text())
    jobs = {}
    for block in report["blocks"].values():
        # Replay paths in the campaign report are relative to the repository root.
        replay = json.loads(Path(block["path"]).read_text())
        for job in replay["jobs"]:
            row = job["row"]
            jobs[row["job_id"]] = row

    labels = {(65, "zero"): "Coarse", (129, "zero"): "Fine", (129, "staged"): "Fine · staged"}
    colors = {(65, "zero"): "#DBE9EF", (129, "zero"): "#EEEEEB", (129, "staged"): "#BDE1D3"}
    figure, panels = plt.subplots(1, 2, figsize=(9, 5.4))
    figure.subplots_adjust(top=0.77, bottom=0.13, left=0.08, right=0.98, wspace=0.19)
    figure.text(0.03, 0.95, "Heat solves by trial and job order", fontsize=17, weight="bold")
    figure.text(0.03, 0.89, "Each box is one eight-rank Slurm job. Rows follow the frozen order within each profile.", fontsize=10)
    for ax, profile, title in zip(panels, ("A", "D"), ("Project mount present", "Project mount omitted")):
        trials = [t for t in report["trials"] if t["profile"] == profile]
        ax.set_title(title, loc="left", fontsize=12, weight="bold", pad=7)
        ax.set(xlim=(-0.5, 2.53), ylim=(len(trials) - 0.42, -0.6))
        ax.set_xticks(range(3), ["First job", "Second", "Third"])
        trial_labels = [t["trial"] + (" †" if t["refusals"] else "") for t in trials]
        ax.set_yticks(range(len(trials)), trial_labels)
        ax.tick_params(length=0, labelsize=9, pad=3)
        for spine in ax.spines.values():
            spine.set_visible(False)
        for y, trial in enumerate(trials):
            for x, identifier in enumerate(trial["accepted_jobs"]):
                job = jobs[identifier]
                key = (job["grid"], job["requested_start"])
                invalid = "failure" in job
                ax.add_patch(FancyBboxPatch((x - 0.43, y - 0.33), 0.86, 0.66,
                                           boxstyle="round,pad=0.025,rounding_size=0.08",
                                           facecolor=colors[key], edgecolor="#923F21" if invalid else "#87928D",
                                           linewidth=1.4 if invalid else 0.6))
                ax.text(x, y, labels[key] + (" *" if invalid else ""), ha="center", va="center", fontsize=9)
    figure.text(0.03, 0.041, "* Saved field failed independent checking.   † Direct reuse requested and refused before staging.", fontsize=9)
    figure.text(0.03, 0.008, "Staged jobs reused a coarse field. All 20 final fields passed.", fontsize=9)
    figure.savefig(output_path, dpi=175, facecolor="white")
    plt.close(figure)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    render(args.report, args.output)
