"""Reproduce the LAMMPS figure with python -m docs.ambit.figures.lammps_profile_dotplot."""
from __future__ import annotations

from collections import Counter

from .noaa_observable_dotplot import DEST, load_trials
from .profile_dotplot import Column, draw_profile_trials
import matplotlib.pyplot as plt
from matplotlib.figure import Figure


COUNT_TICKS = (0, 1, 2, 3)
COLUMNS = (
    Column("jobs", "Accepted\njobs", "s", COUNT_TICKS),
    Column("trajectory_attempts", "Trajectory file\nopen attempts", "D", COUNT_TICKS),
    Column("trajectory_opens", "Successful trajectory\nfile opens", "^", COUNT_TICKS),
)
STAGES = (
    ("Job submission", "Slurm scheduler", 0, 0),
    ("Frame production and histogram analysis", "Worker processes on compute nodes", 1, 2),
)


def build_figure() -> Figure:
    trials, _ = load_trials("trajectory")
    counts = Counter()
    extra_attempts = []
    for _, trial in trials:
        values = tuple(trial["metrics"][col.key]["total"] for col in COLUMNS)
        counts[values] += 1
        if values == (3, 3, 2):
            extra_attempts.append((trial["block"], trial["profile"]))

    if set(counts) != {(2, 2, 2), (3, 3, 2)} or extra_attempts != [("trajectory-04", "A"), ("trajectory-04", "C")]:
        raise ValueError("the released counts no longer support the caption")
    notes = [
        "LAMMPS trajectory analysis. Repetitions 1–5 run from top to bottom within each profile. All three axes show counts per trial.",
        f"In {counts[2, 2, 2]} of {len(trials)} trials, Slurm accepted two jobs and workers opened the trajectory file twice, once to write and once to read.",
        "In repetition 4 under A and C, the first histogram job attempted the read before the file existed. Each trial recorded",
        "three accepted jobs and three open attempts, of which two succeeded.",
    ]
    return draw_profile_trials(trials, COLUMNS, STAGES, notes)


def main() -> None:
    dest = DEST.with_name("ambit_isc27_lammps_profile_dotplot_stages")
    dest.parent.mkdir(parents=True, exist_ok=True)
    fig = build_figure()
    fig.savefig(dest.with_suffix(".pdf"), metadata={"Title": "LAMMPS trajectory activity by assigned worker access profile"})
    fig.savefig(dest.with_suffix(".png"), dpi=250)
    plt.close(fig)


if __name__ == "__main__":
    main()
