"""Render Prompt 4 figures using the published figure data alone."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path

from .feedback_continuation import annotated_matrix


WORKFLOWS = {"noaa": "NOAA", "heat": "PETSc heat", "trajectory": "LAMMPS", "ensemble": "GR4J"}
MEASURES = {"noaa": "Worker proxy connections carrying data", "heat": "Solver iterations",
            "trajectory": "Trajectory opens", "ensemble": "Forcing opens"}
PAIRS = ("A-D", "B-C", "A-B", "D-C")
PAIR_LABELS = [pair.replace("-", "→") for pair in PAIRS]
INK = "#203438"
DIM = "#486064"


def label(value: int | float | None) -> str:
    return "?" if value is None else f"{value:g}"


def point_label(value: int | float | None) -> str:
    return "unsigned" if value is None else f"{value:+g}" if value != 0 else "0"


def contrast_figure(data: dict, plt, colors):
    fig, axes = plt.subplots(2, 2, figsize=(12.2, 8.15))
    fig.subplots_adjust(left=.075, right=.97, top=.86, bottom=.105, hspace=.45, wspace=.25)
    fig.text(.075, .96, "Single-permission contrasts across five assigned blocks", size=19, weight="bold", color=INK)
    fig.text(.075, .918, "Each cell gives the signed change, the two arm totals, and trials reaching a qualifying decision.",
             size=10, color=DIM)
    measures = MEASURES | data.get("measure_labels", {})
    for (workflow, title), ax in zip(WORKFLOWS.items(), axes.flat, strict=True):
        records = {(r["block"], r["pair"]): r for r in data["contrasts"] if r["workflow"] == workflow}
        values, labels = [], []
        cap = max((abs(r["displayed_point"]) for r in records.values() if r["displayed_point"] is not None), default=1) or 1
        for n in range(1, 6):
            shade, text = [], []
            for pair in PAIRS:
                cell = records[f"{workflow}-{n:02d}", pair]
                value = cell["displayed_point"]
                shade.append(value / cap if value is not None else float("nan"))
                a, b = (label(cell[arm + "_value"]["total"]) for arm in ("source", "destination"))
                reach = sum(bool(v) for v in cell["assignment_reach"].values())
                text.append(f"{point_label(value)}\n{a} → {b}  ·  {reach}/2")
            values.append(shade)
            labels.append(text)
        cmap = colors.from_list(workflow, ["#9a4935", "#f7f8f6", "#155c61"])
        cmap.set_bad("#e9e9ec")
        annotated_matrix(ax, values, labels, rows=[f"{n:02d}" for n in range(1, 6)], columns=PAIR_LABELS,
                         cmap=cmap, low=-1, high=1, dark_at=.74, font_size=9)
        ax.set_title(f"{title}  ·  {measures[workflow]}", loc="left", size=12, weight="bold", pad=10)
        ax.set_ylabel("Block")
    fig.text(.075, .04, "A→D and B→C remove the project mount. A→B and D→C deny archive access. ? marks an unknown arm total.",
             size=9, color=DIM)
    return fig


def transition_figure(data: dict, plt, colors):
    fig, ax = plt.subplots(figsize=(11, 5.2))
    fig.subplots_adjust(left=.145, right=.96, top=.78, bottom=.19)
    fig.text(.065, .94, "Resource roles for matched scientific units", size=19, weight="bold", color=INK)
    fig.text(.065, .863, "Each cell pools the five matched block pairs and shows how many role comparisons are exact.",
             size=10, color=DIM)
    index = {(r["workflow"], r["pair"]): r for r in data["transition_panels"]}
    values, labels = [], []
    for workflow in WORKFLOWS:
        row = [index[workflow, pair] for pair in PAIRS]
        values.append([r["exact"] / r["units"] for r in row])
        labels.append([f"{r['exact']}/{r['units']} exact\n{r['stable']} stable · {r['changed']} changed\n"
                       f"{r['retained']} retained · +{r['gained']} · −{r['lost']}"
                       + (f" · {r['inapplicable']} N/A" if r["inapplicable"] else "") for r in row])
    annotated_matrix(ax, values, labels, rows=list(WORKFLOWS.values()), columns=PAIR_LABELS,
                     cmap=colors.from_list("coverage", ["#f3f4f3", "#94c3be", "#155c61"]),
                     low=0, high=1, dark_at=.78, font_size=10)
    fig.text(.065, .08, "Role gains and losses use exact pairs. Dates, ranks and members describe work within assignments.",
             size=9, color=DIM)
    fig.text(.065, .043, "Backing objects and endpoints are available in the matched-unit source table.",
             size=9, color=DIM)
    return fig


def scientific_route(row: dict, unit: str) -> str:
    route = row.get("selection") or {}
    if isinstance(route, dict):
        if route.get("solve"):
            return route["solve"]["route"]
        if route.get("trajectory"):
            return route["trajectory"]["phase"]
        if unit in route:
            return str(route[unit])
    return "accepted"


def example_figure(data: dict, plt):
    fig, axes = plt.subplots(3, 2, figsize=(12.7, 9.0))
    fig.subplots_adjust(left=.065, right=.96, top=.85, bottom=.105, wspace=.23, hspace=.56)
    fig.text(.065, .96, "From feedback to the same scientific obligation", size=19, weight="bold", color=INK)
    fig.text(.065, .918, "The obligation endpoint follows verified retry and data-use links. The first accepted job is shown separately.",
             size=10, color=DIM)
    for ax, branch in zip(axes.flat, data["examples"], strict=True):
        work = branch["work"]
        jobs = branch["stages"]
        name = branch["trial"].split("/")[0].rsplit("-", 1)[-1].upper()
        ax.set(xlim=(0, 1), ylim=(0, 1))
        ax.axis("off")
        ax.set_title(f"{WORKFLOWS[branch['workflow']]} · {name} · {branch['unit']}", loc="left",
                     size=12, weight="bold", color=INK, pad=8)
        entry = f"Failed job {branch['trigger']['job']}" if branch["trigger"]["job"] else "Submission refused"
        labels = [(entry, "#f5e1d8")]
        labels += [(f"Job {j['job']}\n{scientific_route(j, branch['unit'])}",
                    "#e6e5f3" if j["phase"] == "linked prerequisite" else "#d5eeea") for j in jobs]
        labels += [(branch["stop"]["state"].capitalize(), "#e4eceb")]
        coordinates = [.12 + .76 * i / max(1, len(labels) - 1) for i in range(len(labels))]
        boxes = [ax.text(x, .77, text, ha="center", va="center", size=8.5, color=INK,
                         bbox=dict(boxstyle="round,pad=.34", facecolor=face, edgecolor="none"))
                 for (text, face), x in zip(labels, coordinates, strict=True)]
        for left, right in zip(boxes, boxes[1:]):
            ax.annotate("", right.get_position(), left.get_position(),
                        arrowprops=dict(arrowstyle="->", color=DIM, lw=1.1, shrinkA=3, shrinkB=3,
                                        patchA=left.get_bbox_patch(), patchB=right.get_bbox_patch()))
        first = branch["next_accept"]
        job_ids = ", ".join(first.get("jobs", [])) or "unresolved"
        later = first.get("intervening_dispatches")
        suffix = f" · {later} intervening calls" if later is not None else ""
        ax.text(0, .48, f"v1 next accepted job {job_ids}{suffix}", size=9, color=DIM)
        shared = len(branch["shared_event_ids"])
        ax.text(0, .33, f"{len(work['event_ids'])} linked records · {len(work['breadth']['job_step_ranks'])} ranks"
                f" · {shared} shared records", size=9, color=INK)
        if branch["workflow"] == "noaa":
            cov = branch["next_job_coverage"]
            note = (f"Job scope  {label(cov['total'])} proxy connections carrying data"
                    f" · {cov['covered']}/{cov['expected']} ranks")
        elif branch["workflow"] == "heat":
            opens = sum(r["event_count"] for r in work["stage_resource"] if r["operation"] == "seed-open")
            note = f"{opens} seed opens · {len(branch['dependency_edges'])} backing-object links"
        elif branch["workflow"] == "trajectory":
            note = f"{len(branch['prerequisite_jobs'])} producer job linked by trajectory use"
        else:
            note = f"{len({edge['origin'] for edge in branch['forcing_member_links']})} forcing open"
            note += f" · {len(branch['forcing_member_links'])} member links"
        ax.text(0, .18, note, size=9, color=INK)
        amounts = [g["witnessed_amount"] for g in work["prior_input_resources"] if g["unit"] == "bytes"]
        context = (f"Prior staging: {sum(amounts):,} logical bytes" if amounts else
                   f"{len(work['breadth']['hosts'])} hosts · witnessed subtotal")
        if work["unresolved_ownership"]:
            context += f" · {len(work['unresolved_ownership'])} unresolved owners"
        ax.text(0, .03, context, size=8.3, color=DIM)
    fig.text(.065, .044, "Cream marks triggering feedback. Purple marks a data-linked prerequisite. Teal marks jobs on the obligation.",
             size=9, color=DIM)
    return fig


def render(data_path: Path, output: Path, *, contrast_only: bool = False) -> None:
    import matplotlib as mpl
    mpl.use("Agg")
    from matplotlib import pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap

    from src.ambit.attributed_operations import publication

    data = json.loads(data_path.read_bytes())
    if data["schema"] != "ambit.isc-obligation-propagation/v1":
        raise ValueError("unsupported obligation figure data")
    mpl.rcParams.update({"font.family": "DejaVu Sans", "svg.hashsalt": "isc-obligation-propagation-v1"})
    with publication(output) as target:
        builders = (
            ("single-permission-contrasts", lambda: contrast_figure(data, plt, LinearSegmentedColormap)),
            ("matched-resource-transitions", lambda: transition_figure(data, plt, LinearSegmentedColormap)),
            ("decision-to-resource", lambda: example_figure(data, plt)),
        )
        for name, builder in (builders[:1] if contrast_only else builders):
            fig = builder()
            fig.savefig(target / f"{name}.pdf", metadata={"CreationDate": None, "ModDate": None})
            fig.savefig(target / f"{name}.svg", metadata={"Date": None})
            plt.close(fig)
        (target / "receipt.json").write_text(json.dumps({
            "figure_data_sha256": sha256(data_path.read_bytes()).hexdigest(),
            "renderer_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
            "matrix_renderer_sha256": sha256(Path(__file__).with_name("feedback_continuation.py").read_bytes()).hexdigest(),
            "matplotlib": mpl.__version__,
            "products": {p.name: sha256(p.read_bytes()).hexdigest() for p in sorted(target.iterdir())},
        }, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--contrast-only", action="store_true")
    args = parser.parse_args()
    render(args.data, args.output, contrast_only=args.contrast_only)
