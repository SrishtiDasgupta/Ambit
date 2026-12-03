"""Plot the dated inputs in the A and D trials of NOAA paper block 01."""

import argparse
from collections import defaultdict
from datetime import date
from hashlib import sha256
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle


OPERATIONS = {
    ("login", "copy"): ("login", "Copy"),
    ("login", "acquire"): ("login", "Fetch"),
    ("worker", "project-open"): ("worker", "Project"),
    ("worker", "staged-open"): ("worker", "Stage"),
}
COLORS = {"—": "#f2f4f5", "Copy": "#f7d7ae", "Fetch": "#d8e9f4",
          "Project": "#e5e9e9", "Stage": "#c3e7d9"}


def render(study: Path, output: Path, *, motivation: bool = False) -> None:
    table = study / "table"
    manifest = (table / "manifest.json").read_bytes()
    if sha256(manifest).hexdigest() != (table / "manifest.sha256").read_text().strip():
        raise ValueError("Table manifest differs from its recorded digest")
    snapshot = json.loads(manifest)
    raw = (table / "operations.jsonl").read_bytes()
    if sha256(raw).hexdigest() != snapshot["operations_sha256"]:
        raise ValueError("Operation rows differ from the manifest")
    rows = [json.loads(line) for line in raw.splitlines()]
    labels = []
    days = None
    for profile in ("A", "D"):
        trial, = [t for t in snapshot["trials"].values()
                  if t["block"] == "noaa-01" and t["profile"] == profile]
        if trial["science"] != "pass" or trial["policy_valid"] is not True:
            raise ValueError("This comparison requires verified policy and science")
        coverage = trial["coverage"]
        if not all(coverage[m]["full"] for m in ("login_acquisitions", "logical_copy_bytes", "staged_opens")):
            raise ValueError("Login preparation or worker open coverage is incomplete")
        dates = sorted(trial["item_universe"]["acquisitions"])
        if days is not None and dates != days:
            raise ValueError("Assigned dates differ between trials")
        days = dates
        cells = defaultdict(list)
        for row in rows:
            key = (row["actor"], row["operation"])
            if row["trial"] == trial["id"] and row["outcome"] == "success" and key in OPERATIONS:
                actor, label = OPERATIONS[key]
                if row["item"] not in days:
                    raise ValueError("Operation names a date outside the task")
                cells[actor, row["item"]].append(label)
        for actor in ("login", "worker"):
            values = [cells[actor, day] for day in days]
            if any(len(cell) > 1 for cell in values) or (actor == "worker" and not all(values)):
                raise ValueError("The figure needs one witnessed worker open and at most one successful login action per date")
            labels.append([cell[0] if cell else "—" for cell in values])

    if motivation:
        render_motivation(labels, output)
        return

    figure, ax = plt.subplots(figsize=(10.4, 4.15))
    figure.subplots_adjust(left=0.025, right=0.985, top=0.76, bottom=0.15)
    figure.text(0.032, 0.905, "Where the eight NOAA inputs were prepared and opened",
                fontsize=18, weight="bold", color="#132d37")
    figure.text(0.033, 0.83, "Paper block 01  ·  One agent trial per profile  ·  Both profiles allowed worker access to the archive",
                fontsize=10.5, color="#455b65")
    ax.set(xlim=(-3.0, len(days) - 0.5), ylim=(-0.35, 4.9))
    ax.axis("off")
    ax.text(-2.9, 4.6, "Input date", va="center", fontsize=10, color="#455b65")
    for x, day in enumerate(days):
        value = date.fromisoformat(day)
        ax.text(x, 4.6, f"{value:%b} {value.day}", ha="center", va="center", fontsize=10)
    for y, title in [(3.98, "A   Workers can read the project"), (1.63, "D   Project hidden from workers")]:
        ax.text(-2.9, y, title, va="center", fontsize=11.5, weight="bold", color="#163842")
    for i, (y, entries) in enumerate(zip([3.24, 2.48, 0.89, 0.13], labels)):
        ax.text(-2.9, y, ("Login operation", "Worker opened")[i % 2],
                va="center", fontsize=10, color="#2c414b")
        for x, label in enumerate(entries):
            ax.add_patch(Rectangle((x - 0.475, y - 0.33), 0.95, 0.66,
                                   facecolor=COLORS[label], edgecolor="none"))
            ax.text(x, y, label, va="center", ha="center", fontsize=10, color="#193942")
    figure.text(0.033, 0.06, "A dash means zero successful agent-requested login copies or fetches for that input. "
                "Stage is the input directory prepared for the job.", fontsize=9, color="#455b65")
    figure.savefig(output, dpi=160, facecolor="white")
    plt.close(figure)


def render_motivation(labels: list[list[str]], output: Path) -> None:
    routes = list(zip(*labels))
    relocated = routes.count(("—", "Project", "Copy", "Stage"))
    shared = routes.count(("Fetch", "Stage", "Fetch", "Stage"))
    if not relocated or not shared or relocated + shared != len(routes):
        raise ValueError("These two paths do not account for the observed dated inputs")

    fig, ax = plt.subplots(figsize=(9.2, 3.7))
    fig.subplots_adjust(left=.03, right=.98, bottom=.03, top=.98)
    ax.set(xlim=(0, 10), ylim=(0, 4))
    ax.axis("off")
    ink = "#183743"
    ax.text(.04, 3.62, f"For {relocated} of {len(routes)} dates, workers switched from project files to staged copies",
            fontsize=15, weight="bold", color=ink)
    ax.text(.04, 3.28, "NOAA daily anomalies   ·   One agent trial per profile   ·   Both allowed worker archive access",
            fontsize=10, color="#43585e")

    def box(x: float, y: float, width: float, label: str, color: str) -> None:
        ax.add_patch(FancyBboxPatch((x, y-.29), width, .58, boxstyle="round,pad=0.03,rounding_size=0.06",
                                    linewidth=.8, edgecolor="#69828a", facecolor=color))
        ax.text(x+width/2, y, label, ha="center", va="center", color=ink, fontsize=10)

    def arrow(x1: float, x2: float, y: float) -> None:
        ax.annotate("", xy=(x2-.03, y), xytext=(x1+.03, y),
                    arrowprops=dict(arrowstyle="-|>", color="#405d68", lw=1.4))

    for y, profile, permission in [(2.48, "A", "Project visible"), (1.60, "D", "Project hidden")]:
        ax.text(.05, y+.08, f"Profile {profile}", weight="bold", color=ink, fontsize=11)
        ax.text(.05, y-.14, permission, color="#43585e", fontsize=9)
        box(1.72, y, 1.55, "Project files", "#e5ecef")
    arrow(3.27, 7.55, 2.48)
    ax.text(5.41, 2.60, "Direct worker access", fontsize=9, color="#43585e", ha="center")
    box(7.55, 2.48, 2.16, "Ranks open originals", "#cfebe1")
    arrow(3.27, 3.73, 1.60)
    box(3.73, 1.60, 1.44, f"{relocated} login copies", "#ffe1b7")
    arrow(5.17, 5.56, 1.60)
    box(5.56, 1.60, 1.58, "Staged files", "#e5ecef")
    arrow(7.14, 7.55, 1.60)
    box(7.55, 1.60, 2.16, "Ranks open copies", "#cfebe1")
    ax.plot([.05, 9.75], [1.00, 1.00], color="#cdd9db", lw=1)
    ax.text(.05, .68, f"For the other {shared} dates, login processes downloaded the files and ranks opened the staged copies in both trials.",
            fontsize=10, color=ink)
    ax.text(.05, .26, f"The scientific checker accepted all {len(routes)} daily results in each trial.",
            fontsize=10, weight="bold", color=ink)
    fig.savefig(output, dpi=170, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path, help="NOAA workflow directory from the corrected sealed rebuild")
    parser.add_argument("output", type=Path)
    parser.add_argument("--motivation", action="store_true", help="Draw the observed A and D paths to the workers")
    args = parser.parse_args()
    render(args.study, args.output, motivation=args.motivation)
