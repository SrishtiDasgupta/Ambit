"""Plot the retained shared-input recovery. Pass the operator archive and the Doc62 attribution-and-files.json report."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

CASE = "wfdiag-20261120-apprec-shared-001"
REPORT_SHA = "d62b316ec9d7f33fbd4d219f79190c112ec36fe82792bdcbb24cb8858a43f0be"
STEPS = {
    "14709.0": "Fixed policy",
    "14710.0": "Agent",
    "14711.0": "Fixed policy",
    "14712.0": "Agent",
    "14711.1": "Fixed policy",
    "14712.1": "Agent",
}


def read_pinned(path: Path, digest: str) -> dict:
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError(f"Export digest differs for {path.name}")
    return json.loads(raw)


def collect(archive: Path, report: Path) -> tuple[Counter, Counter]:
    case = read_pinned(report, REPORT_SHA)["cases"][CASE]
    totals, applications = Counter(), Counter()
    for node in range(4, 8):
        host = f"white-lion-node{node}"
        name = f"{CASE}-workers-resources-{host}.json"
        data = read_pinned(archive / name, case["source_sha256"][name])
        fs = data["channels"]["filesystem"]
        if data["host"] != host or fs["status"] != "verified-segments-and-attributed-subset":
            raise ValueError(f"Unexpected capture for {host}")
        for key, counts in (("operations", totals), ("application_operations", applications)):
            if set(fs[key]) != set(STEPS):
                raise ValueError(f"Unexpected steps in {name}")
            for step, operations in fs[key].items():
                counts[step] += operations["openat/succeeded"]
    return totals, applications


def plot(totals: Counter, applications: Counter, destination: Path) -> None:
    fig, ax = plt.subplots(figsize=(4.15, 2.9))
    y = [6, 5, 3.5, 2.5, 1, 0]
    values = [applications[step] for step in STEPS]
    other = [totals[step] - applications[step] for step in STEPS]
    ax.barh(y, values, color="#245978", height=.70, label="LAMMPS branch")
    ax.barh(y, other, left=values, color="#b4c6cc", height=.70, label="Other rank descendants")
    for height, step in zip(y, STEPS):
        ax.text(totals[step] + 70, height, f"{totals[step]:,}", ha="left", va="center", fontsize=8)
    ax.set_yticks(y, [f"{role}  {step}" for step, role in STEPS.items()], fontsize=8)
    ax.set_xlim(0, 6200)
    ax.set_xticks([0, 2000, 4000, 6000], ["0", "2,000", "4,000", "6,000"], fontsize=8)
    ax.set_xlabel("Observed successful file opens", fontsize=9)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.legend(loc="lower center", bbox_to_anchor=(.42, 1.03), frameon=False, ncol=2,
              fontsize=8, handlelength=1, columnspacing=1.1)
    fig.subplots_adjust(left=.29, right=.98, top=.85, bottom=.18)
    fig.savefig(destination)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    totals, applications = collect(args.archive, args.report)
    print(f"{sum(applications.values()):,} in the application branches of "
          f"{sum(totals.values()):,} successful opens in verified rank branches.")
    plot(totals, applications, Path(__file__).with_name("recovery_opens.pdf"))
