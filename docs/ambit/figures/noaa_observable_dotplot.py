"""Plot all NOAA assignments from the receipt-bound RQ1 accounting release."""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.offsetbox import AnnotationBbox, DrawingArea, HPacker, TextArea
from matplotlib.patches import Rectangle


ROOT = Path(__file__).resolve().parents[3]
RELEASE = ROOT / "output" / "isc27-rq1-v1"
DEST = ROOT / "output" / "pdf" / "ambit_isc27_noaa_observable_dotplot"
INK, MUTED, GRID = "#20282f", "#475665", "#cfd6dd"
PROFILES = {"A": "#235c91", "B": "#ac5011", "C": "#007867", "D": "#854780"}


@dataclass(frozen=True)
class Observable:
    key: str
    title: str
    stage: str
    marker: str
    ticks: tuple[int, ...]
    tick_labels: tuple[str, ...]


OBSERVABLES = (
    Observable("logical_copy_bytes", "Logical copy bytes", "Login", "o",
               (0, 10_000_000, 20_000_000), ("0", "10M", "20M")),
    Observable("login_dns_queries", "DNS queries", "Login", "D",
               (0, 10, 20), ("0", "10", "20")),
    Observable("jobs", "Accepted jobs", "Slurm", "s",
               (0, 1, 2), ("0", "1", "2")),
    Observable("worker_stage_distinct_proxy_connections_carrying_data",
               "Proxy connections", "Worker", "^", (0, 7, 14), ("0", "7", "14")),
    Observable("worker_stage_positive_receives", "Positive receives", "Worker", "P",
               (0, 3_000, 6_000), ("0", "3,000", "6,000")),
    Observable("worker_acquisitions", "Dated acquisitions", "Worker", "v",
               (0, 4, 8), ("0", "4", "8")),
)


def load_trials(workflow: str = "noaa") -> tuple[list, set[str]]:
    source = (RELEASE / "accounting.json").read_bytes()
    receipt = json.loads((RELEASE / "receipt.json").read_bytes())
    if sha256(source).hexdigest() != receipt["products"]["accounting.json"]:
        raise ValueError("accounting.json differs from its release receipt")
    data = json.loads(source)
    trials = sorted(
        ((key, row) for key, row in data["trials"].items() if row["workflow"] == workflow),
        key=lambda item: (item[1]["block"], item[1]["profile"]),
    )
    expected = [(f"{workflow}-{b:02}", p) for b in range(1, 6) for p in PROFILES]
    if [(row["block"], row["profile"]) for _, row in trials] != expected:
        raise ValueError(f"expected one {workflow} trial per assigned block and profile")
    unresolved = set()
    for pair in data["comparisons"]:
        if pair["workflow"] == workflow and pair["rule"] == "mount":
            for side in ("source", "destination"):
                if pair["rule_verification"][side] == "unresolved":
                    unresolved.add(pair[side])
    return trials, unresolved


def draw() -> None:
    trials, unresolved = load_trials()
    plt.rcParams.update({"font.family": "DejaVu Sans", "pdf.fonttype": 42,
                         "axes.unicode_minus": False})
    fig = plt.figure(figsize=(12.0, 7.65), facecolor="white")
    ax = fig.add_axes((.025, .02, .95, .96))
    ax.set_xlim(0, 7.35)
    ax.set_ylim(25.15, -3.2)
    ax.axis("off")

    def label(x, y, value, *, size=9.5, color=INK, **options):
        ax.text(x, y, value, fontsize=size, color=color, va="center", **options)

    label(0, -2.72, "Resource activity across 20 NOAA trials",
          size=17.5, weight="bold")
    label(0, -1.65, "Assigned worker access", size=9.8, weight="bold")
    for x, p, access in ((1.24, "A", "project mount + archive"), (2.83, "B", "project mount only"),
                         (4.11, "C", "neither"), (4.81, "D", "archive only")):
        label(x, -1.65, p, size=10, weight="bold", color=PROFILES[p])
        label(x+.12, -1.65, access, size=9.8, color=MUTED)

    left = 1.48
    width = .972
    header_y, tick_y, axis_y = -.28, .71, 1.05
    for x, name in ((0, "Block"), (.35, "Profile / trial"), (.97, "Result")):
        label(x, header_y, name, size=9.2, weight="bold")

    row_y = [1.71 + i * .89 + (i // 4) * .63 for i in range(len(trials))]
    bottom = row_y[-1] + .42
    for b in range(5):
        first = row_y[4*b]
        if b % 2:
            ax.add_patch(Rectangle((-.04, first-.46), 7.4, 3*.89+.92,
                                   fc="#f2f5f7", ec="none", zorder=-3))
        y = first-.65
        if b:
            ax.hlines(y, 0, 7.32, color="#aebbc4", lw=.65)
        label(0, first, f"{b+1:02}", size=10.5, weight="bold")
    ax.hlines(bottom+.17, 0, 7.32, color="#aebbc4", lw=.65)

    for col, obs in enumerate(OBSERVABLES):
        x0 = left + col*width
        span = width * .78
        max_tick = obs.ticks[-1]
        center = x0 + span/2
        label(center, -.85, obs.stage, size=8.5, color=MUTED, ha="center")
        # Pack symbol and heading side by side, centered as one typographic unit.
        symbol = DrawingArea(8, 8)
        symbol.add_artist(Line2D([4], [4], marker=obs.marker, color=INK, markersize=5))
        heading = TextArea(obs.title, textprops={"size": 9.15, "weight": "bold", "color": INK})
        ax.add_artist(AnnotationBbox(HPacker(children=[symbol, heading], align="center",
                                             pad=0, sep=3), (center, header_y),
                                     frameon=False, pad=0))
        ax.hlines(axis_y, x0, x0+span, color=MUTED, lw=.7)
        for value, tick_label in zip(obs.ticks, obs.tick_labels):
            x = x0 + span * value/max_tick
            ax.vlines(x, axis_y, bottom, color=GRID, lw=.48, zorder=-1)
            ax.vlines(x, axis_y-.13, axis_y+.13, color=MUTED, lw=.7)
            label(x, tick_y, tick_label, size=8, ha="center", color=MUTED)

        for (key, trial), y in zip(trials, row_y):
            color = PROFILES[trial["profile"]]
            metric = trial["metrics"][obs.key]
            value = metric["subtotal"]
            bound = metric["total"] is None
            if not (0 <= value <= max_tick) or (not bound and value != metric["total"]):
                raise ValueError(f"{key} / {obs.key} incompatible with the released scale")
            ratio = value / max_tick
            x = x0 + span * ratio
            ax.plot(x, y, linestyle="none", marker=obs.marker, markersize=5.8,
                    color=color, markeredgecolor="white", markeredgewidth=.45, zorder=3)
            right = ratio <= .55
            if bound:
                ax.annotate("", (x+.083, y), (x+.019, y),
                            arrowprops={"arrowstyle": "->", "lw": .83, "color": color,
                                        "shrinkA": 0, "shrinkB": 0, "mutation_scale": 6})
            dx = (.101 if bound else .043) if right else -.045
            label(x+dx, y, ("≥" if bound else "") + f"{value:,}",
                  ha="left" if right else "right", size=8.45)

    for (key, trial), y in zip(trials, row_y):
        p = trial["profile"]
        row_id = key.split("/")[0].rsplit("-", 1)[-1].upper()
        label(.35, y, p, color=PROFILES[p], weight="bold")
        label(.48, y, row_id + ("*" if key in unresolved else ""), size=8.8)
        result = "No job" if trial["submissions"]["closed_zero"] else trial["science"].capitalize()
        label(.97, y, result, size=8.8)

    notes = [
        "A right arrow and ≥ give the observed lower bound. An unmarked 0 is an exact zero within that observable’s scope.  M = one million bytes.",
        "Worker connections carried data. Receives count positive kernel records on eligible proxy sockets. Acquisitions count successful dated inputs.",
        "* Worker mount verification was incomplete in these assigned C trials.",
    ]
    for i, note in enumerate(notes):
        label(0, bottom+.78+i*.69, note, size=8.8, color=MUTED)

    DEST.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(DEST.with_suffix(".pdf"), metadata={"Title": "Resource activity across 20 NOAA trials",
                "Subject": "Six RQ1 observables from the receipt-bound NOAA accounting release"})
    fig.savefig(DEST.with_suffix(".png"), dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    draw()
