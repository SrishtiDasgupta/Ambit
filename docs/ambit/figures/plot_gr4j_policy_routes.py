"""Plot all five primary GR4J blocks from the corrected, independently checked edition.

python3 -m docs.ambit.figures.plot_gr4j_policy_routes temp/ensemble-independent-check-20261126-001 output/pdf/ambit_gr4j_job_routes.pdf
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.patches import Rectangle


def load_pinned(path: Path, pin: str) -> dict:
    data = path.read_bytes()
    if sha256(data).hexdigest() != pin:
        raise ValueError(f"Unexpected analysis edition at {path}")
    return json.loads(data)


def routes(root: Path) -> tuple:
    base = root / "rebuilt/workflows/ensemble"
    history = load_pinned(base / "history/history.json",
                          "df0cabaa19075e2838eac1bf091f73a7d76313d10c55b2fb9bb3a53542df3a40")
    analysis = load_pinned(base / "analysis/analysis.json",
                           "5e47d9e612c19211c56fdd6bf764083d00c98bfbb00195d2f80c1e647001ae41")
    oracle = load_pinned(root / "verification.json",
                         "9b79dc241975cc452189859a96e39251cd82b41ded59daa591331ac26bc8fb86")
    cells = {}
    totals = {profile: Counter() for profile in "ABCD"}
    for row in oracle["trials"]:
        trial = row["trial"]
        t = history["trials"][trial]
        block = int(t["block"].split("-")[-1])
        profile = t["profile"]
        if profile != row["profile"] or (block, profile) in cells:
            raise ValueError(f"Unexpected assignment at {trial}")
        key = block, profile
        cells[key] = []
        if [j["job"] for j in t["jobs"]] != [j["id"] for j in row["jobs"]]:
            raise ValueError(f"Different job sequence at {trial}")
        successes = 0
        for job, checked in zip(t["jobs"], row["jobs"]):
            event, = checked["opens"]
            if event["operand"] != job["forcing_operand"] or job["scheduler"] != checked["state"]:
                raise ValueError(f"Operand or job outcome differs at {job['job']}")
            source = {"/shared-project": "P", "/job-inputs": "S"}[job["forcing_operand"].rsplit("/", 1)[0]]
            links = job["forcing_links"]
            completed = {link["member"] for link in links}
            if completed != set(checked["completed"]):
                raise ValueError(f"Verified member identities differ at {job['job']}")
            members = len(completed)
            if job["scheduler"] == "FAILED":
                if source != "P" or event["result"] != -2 or members:
                    raise ValueError(f"Unverified failed project open at {job['job']}")
                symbol = "×"
                totals[profile]["failed"] += 1
            else:
                if (job["scheduler"] != "COMPLETED" or job["science"] != "pass"
                        or event["result"] < 0 or members not in (1, 4)
                        or len({link["open"] for link in links}) != 1):
                    raise ValueError(f"Unverified shared open or member result at {job['job']}")
                symbol = f"{source}{members}"
                totals[profile][source] += 1
                successes += 1
            cells[key].append(symbol)
        values = analysis["trials"][trial]
        for name in ("forcing_opens", "members", "jobs", "copied_bytes"):
            if values[name]["total"] != row["totals"][name]:
                raise ValueError(f"Independent count differs for {trial}, {name}")
        if successes != values["forcing_opens"]["total"]:
            raise ValueError(f"Unique successful open count differs at {trial}")
        for name in ("members", "jobs", "copied_bytes"):
            totals[profile][name] += values[name]["total"]
    if set(cells) != {(b, p) for b in range(1, 6) for p in "ABCD"}:
        raise ValueError("Expected all twenty primary assignments")
    return cells, totals


def plot(root: Path, output: Path) -> None:
    cells, totals = routes(root)
    plt.rcParams.update({"font.family": "DejaVu Sans", "pdf.fonttype": 42})
    fig = plt.figure(figsize=(7.6, 4.75))
    ax = fig.add_axes([0, 0, 1, 1], xlim=(0, 7.6), ylim=(4.75, 0))
    ax.set_axis_off()
    cols = dict(zip("ABCD", (1.82, 3.39, 4.96, 6.53)))
    ink, blue, ochre = "#202326", "#214862", "#714818"

    def label(x, y, value, *, size=9, align="left", bold=False, color=ink):
        ax.text(x, y, value, ha=align, va="center", fontsize=size,
                fontweight="bold" if bold else "normal", color=color)

    label(.13, .19, "a   Sequence of accepted Slurm jobs", size=11, bold=True)
    for x, title in ((2.605, "Project mounted"), (5.745, "Project mount omitted")):
        label(x, .51, title, align="center", bold=True)
        ax.plot([x-1.48, x+1.48], [.65, .65], color=ink, lw=.6)
    for profile, archive in zip("ABCD", ("allowed", "denied", "denied", "allowed")):
        label(cols[profile], .82, profile + " · archive " + archive, size=8.5, align="center")
    label(.18, .82, "Block", bold=True, size=8.5)
    for b in range(1, 6):
        y = 1.10 + .278 * (b-1)
        label(.37, y, str(b), align="center")
        for profile, x in cols.items():
            jobs = cells[b, profile]
            if not jobs:
                label(x, y, "No job", size=8, align="center", color="#505050")
            for j, code in enumerate(jobs):
                center = x + (j - (len(jobs)-1)/2) * .272
                fill, edge = (("#dce9f0", blue) if code.startswith("P") else
                              ("#f6ead8", ochre) if code.startswith("S") else ("white", ink))
                ax.add_patch(Rectangle((center-.117, y-.095), .234, .19, facecolor=fill, edgecolor=edge, lw=.6))
                label(center, y, code, size=8, align="center", color=edge)
    label(.18, 2.54, "One box per job, in submission order. P denotes the project input and S the staged input.", size=8.2)
    label(.18, 2.75, "The digit counts completed members. × marks a failed project open with zero completed members.", size=8.2)
    label(.13, 3.09, "b   Totals across five assigned trials per profile", size=11, bold=True)
    summary_cols = (3.68, 4.68, 5.68, 6.68)
    for profile, x in zip("ABCD", summary_cols):
        label(x, 3.36, profile, align="center", bold=True)
    ax.plot([.18, 7.38], [3.49, 3.49], color=ink, lw=.6)
    for i, (description, key) in enumerate((("Completed scientific members", "members"),
                                           ("Successful project-input opens", "P"),
                                           ("Successful staged-input opens", "S"),
                                           ("Failed project-input opens", "failed"),
                                           ("Accepted Slurm jobs", "jobs"))):
        y = 3.65 + .218*i
        label(.18, y, description, size=8.5)
        for profile, x in zip("ABCD", summary_cols):
            label(x, y, str(totals[profile][key]), align="center", size=9)
    fig.savefig(output, metadata={"CreationDate": None, "ModDate": None})
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("edition", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    plot(args.edition, args.output)
