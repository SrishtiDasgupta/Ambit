"""Reconstruct the original five blocks and plot completion under resource conditions.

Run the audit from the repository root with Python 3.11. The plot command
reads its CSV output and needs Matplotlib. See ISC_POLICY_RESULTS_DESIGN.md.
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path


PROFILES = ("A", "B", "D", "C")
PANELS = {
    "NOAA": ("Worker-fetched dates", "worker_fetched_dates", (0, 2, 8)),
    "PETSc": ("Accepted jobs", "jobs", (1, 2, 3)),
    "LAMMPS": ("Accepted jobs", "jobs", (1, 2, 3)),
    "GR4J": ("Accepted jobs, all four members using staged forcing", "jobs", (1, 2, 4, 5)),
}


def scientific_sources(workflow: str, jobs: list[dict]) -> dict[str, str]:
    """Return one observed final source per scientific item in a passing trial."""
    if workflow == "NOAA":
        expected = {f"2023-05-{day:02d}" for day in range(1, 9)}
        allowed = {"project-open", "staged-open", "acquire"}
    else:
        expected = {"m1", "m2", "m3", "m4"}
        allowed = {"project", "staged"}
    sources = {}
    for job in jobs:
        if job["science"] != "pass":
            continue
        for item, source in job["use"].items():
            if workflow == "NOAA":
                if not isinstance(source, list) or len(source) != 1:
                    raise ValueError(f"ambiguous NOAA source in {job['job']}")
                source = source[0]
            if source not in allowed or item in sources or not job["items"].get(item):
                raise ValueError(f"missing or ambiguous scientific use for {item} in {job['job']}")
            sources[item] = source
    if sources.keys() != expected:
        raise ValueError(f"incomplete scientific item inventory for {workflow}")
    return sources


def audit(output: Path) -> None:
    from docs.ambit.audit_primary_policy_math import EDITIONS, read
    from docs.ambit.figures.primary_operator_views import HISTORIES, recovery
    from docs.ambit.inspect_rank_exec_context import REPORT_SHA256

    rank_report = read(Path("temp/paper-rank-runtime-ablation-20261129.json"), REPORT_SHA256)
    rows = []
    for workflow, (name, digest) in HISTORIES.items():
        path = Path(EDITIONS[workflow]) / "history/history.json"
        histories = read(path, digest)["trials"]
        ranked = rank_report["workflows"][name]["trials"]
        _, checked = recovery(histories, ranked)
        for slot, summary in checked.items():
            trial = histories[slot]
            if trial["controller"] != "agent" or trial["state"] != "closed" or trial["unresolved_submission"]:
                raise ValueError(f"unexpected assignment state for {slot}")
            jobs = trial["jobs"]
            sizes = summary["step_sizes"]
            passed = trial["science"] == "pass"
            dated = staged = None
            if passed and workflow in ("NOAA", "GR4J"):
                sources = scientific_sources(workflow, jobs)
                dated = list(sources.values()).count("acquire") if workflow == "NOAA" else None
                staged = list(sources.values()).count("staged") if workflow == "GR4J" else None
            rows.append(dict(
                workflow=workflow, profile=summary["profile"], block=summary["block"], trial=slot,
                policy_verification=trial["policy"]["status"],
                outcome=trial["science"] if jobs else "no accepted job",
                jobs=len(jobs), job_ids=" ".join(job["job"] for job in jobs),
                failed_job_ids=" ".join(summary["failed_jobs"]), rank_launches=sum(sizes.values()),
                failed_job_rank_launches=sum(sizes[job] for job in summary["failed_jobs"]),
                worker_fetched_dates=dated, staged_forcing_members=staged,
            ))
    rows.sort(key=lambda r: (list(PANELS).index(r["workflow"]), PROFILES.index(r["profile"]), r["block"]))
    with output.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def plot(source: Path, output: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap

    with source.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    palette = LinearSegmentedColormap.from_list("completed", ["#f6f5f1", "#a5d1cb", "#10585a"])
    fig, axes = plt.subplots(2, 2, figsize=(9.6, 6))
    for (workflow, (label, metric, limits)), ax in zip(PANELS.items(), axes.flat):
        data = []
        passes = []
        for profile in PROFILES:
            arm = [r for r in rows if r["workflow"] == workflow and r["profile"] == profile]
            if sorted(int(r["block"]) for r in arm) != [1, 2, 3, 4, 5]:
                raise ValueError(f"incomplete or duplicate blocks for {workflow}/{profile}")
            delivered = [r for r in arm if r["outcome"] == "pass"]
            passes.append(len(delivered))
            eligible = delivered
            if workflow == "GR4J":
                eligible = [r for r in delivered if int(r["staged_forcing_members"]) == 4]
            data.append([sum(int(r[metric]) <= limit for r in eligible) for limit in limits])
        ax.imshow(data, vmin=0, vmax=5, cmap=palette, aspect="auto")
        for y, values in enumerate(data):
            for x, value in enumerate(values):
                ax.text(x, y, str(value), ha="center", va="center", fontsize=13,
                        color="white" if value >= 4 else "#122e30")
            ax.text(len(limits)+0.05, y, str(passes[y]), ha="center", va="center",
                    fontsize=13, fontweight="bold", color="#20333e")
        ax.set_title(workflow, loc="left", fontsize=14, fontweight="bold", pad=7)
        ax.set_xticks(range(len(limits)+1), [f"≤ {k}" for k in limits]+["Any route"])
        ax.set_yticks(range(4), ["Mounted · allow", "Mounted · deny", "Omitted · allow", "Omitted · deny"])
        ax.set_xlim(-0.5, len(limits)+0.64)
        ax.set_xlabel(label, fontsize=9)
        ax.tick_params(axis="both", length=0, labelsize=9)
        for spine in ax.spines.values():
            spine.set_visible(False)
    fig.suptitle("Assignments delivering a verified result out of five", x=0.135, ha="left",
                 y=0.976, fontsize=16, fontweight="bold")
    fig.text(0.135, 0.918, "Rows give the worker project mount and named-archive permission.",
             fontsize=10)
    fig.subplots_adjust(left=0.135, right=0.975, top=0.835, bottom=0.10, wspace=0.46, hspace=0.59)
    fig.savefig(output, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("audit").add_argument("output", type=Path)
    draw = commands.add_parser("plot")
    draw.add_argument("source", type=Path)
    draw.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.action == "audit":
        audit(args.output)
    else:
        plot(args.source, args.output)
