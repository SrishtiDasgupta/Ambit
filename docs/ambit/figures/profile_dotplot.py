"""Shared layout for paper figures of trial-level resource activity."""
from __future__ import annotations

from dataclasses import dataclass

from .noaa_observable_dotplot import INK, MUTED, PROFILES
import matplotlib.pyplot as plt
from matplotlib.figure import Figure


@dataclass(frozen=True)
class Column:
    key: str
    heading: str
    marker: str
    ticks: tuple[int, ...]
    unit: str = ""
    exponent: int = 0


def draw_profile_trials(trials: list, columns: tuple[Column, ...],
                        stage_groups: tuple, notes: list[str]) -> Figure:
    plt.rcParams.update({"font.family": "DejaVu Sans", "pdf.fonttype": 42})
    width, height = 514, 261
    fig = plt.figure(figsize=(width/72, height/72), facecolor="white")
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set(xlim=(0, width), ylim=(height, 0))
    ax.set_axis_off()

    def label(x, y, value, *, size=7.6, color=INK, **options):
        ax.text(x, y, value, va="center", color=color, fontsize=size,
                linespacing=1.04, **options)

    left = 84
    column_width = 435 / len(columns)
    span = column_width - 18.5
    band_spacing, repetition_spacing = 35, 5.2
    top = 72
    bottom = top + 3*band_spacing + 4*repetition_spacing + 4
    label(4, 8, "Workflow stage", size=7.6, weight="bold")
    label(4, 20, "Execution context", size=7.2, color=MUTED)
    for stage, context, start, end in stage_groups:
        x1, x2 = left + start*column_width, left + end*column_width + span
        center = (x1+x2)/2
        label(center, 8, stage, size=8.2, weight="bold", ha="center")
        label(center, 20, context, size=7.2, color=MUTED, ha="center")
        ax.hlines(27, x1-2, x2+2, color="#849199", lw=.65)
    label(4, 42, "Worker access\nprofile", weight="bold")
    for band, profile in enumerate(PROFILES):
        mid = top + band*band_spacing + 2*repetition_spacing
        label(4, mid, profile, size=8.9, weight="bold", color=PROFILES[profile])
        if band:
            ax.hlines(mid-band_spacing/2, 4, width-6, color="#c7cdd0", lw=.48)

    for col, obs in enumerate(columns):
        x0 = left + col*column_width
        heading, unit, exponent = obs.heading, obs.unit, obs.exponent
        if exponent:
            heading += "\n" + rf"(×10$^{{{exponent}}}$ {unit})"
        label(x0+span/2, 42, heading, ha="center", weight="medium")
        for value in obs.ticks:
            x = x0 + span*value/obs.ticks[-1]
            label(x, 59, f"{value / 10**exponent:g}", ha="center", size=6.9, color=MUTED)
            ax.vlines(x, 65, bottom, color="#dee2e5", lw=.48, zorder=-1)
            ax.vlines(x, 63, 66, color="#77848b", lw=.5)
        ax.hlines(65, x0, x0+span, color="#89969c", lw=.48)
        for trial_id, trial in trials:
            profile = trial["profile"]
            repetition = int(trial["block"].rsplit("-", 1)[1])
            band = tuple(PROFILES).index(profile)
            y = top + band*band_spacing + (repetition-1)*repetition_spacing
            metric = trial["metrics"][obs.key]
            value = metric["subtotal"]
            bound = metric["total"] is None
            if not (0 <= value <= obs.ticks[-1]) or (not bound and metric["total"] != value):
                raise ValueError(f"{trial_id} / {obs.key} incompatible with the released scale")
            x = x0 + span*value/obs.ticks[-1]
            color = PROFILES[profile]
            mark_id = f"{trial_id}:{obs.key}"
            if bound:
                # The arrow length is typographic. Its origin is the witnessed amount.
                ax.annotate("", (x+7.8, y), (x+.8, y), gid=f"bound:{mark_id}",
                            arrowprops={"arrowstyle": "->", "lw": .74, "color": color,
                                        "shrinkA": 0, "shrinkB": 0, "mutation_scale": 5.2})
            ax.plot(x, y, marker=obs.marker, linestyle="none", markersize=4.05,
                    color=color, markeredgewidth=.26, zorder=3, gid=mark_id)

    ax.hlines(bottom+4, 4, width-6, color="#849199", lw=.55)
    for i, line in enumerate(notes):
        label(4, bottom+13+i*11, line, size=7.2)
    return fig
