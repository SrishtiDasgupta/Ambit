"""Reproduce the PETSc heat figure with python -m docs.ambit.figures.heat_profile_dotplot."""
from __future__ import annotations

from .noaa_observable_dotplot import DEST, load_trials
from .profile_dotplot import Column, draw_profile_trials
import matplotlib.pyplot as plt
from matplotlib.figure import Figure


COLUMNS = (
    Column("logical_copy_bytes", "Logical copy volume", "o", (0, 10_000, 20_000, 30_000, 40_000), "bytes", 3),
    Column("jobs", "Accepted\njobs", "s", (0, 1, 2, 3)),
    Column("seed_opens", "Successful seed\nopens by solver ranks", "^", (0, 4, 8)),
    Column("accepted_solve_iterations", "PETSc solver\niterations", "D", (0, 5, 10, 15, 20, 25)),
)
STAGES = (
    ("Input preparation", "Submission-host processes", 0, 0),
    ("Job submission", "Slurm scheduler", 1, 1),
    ("Scientific execution", "PETSc solver processes on compute nodes", 2, 3),
)


def build_figure() -> Figure:
    trials, _ = load_trials("heat")
    no_job = sum(trial["metrics"]["jobs"]["total"] == 0 for _, trial in trials)
    pair = {trial["profile"]: trial["metrics"] for _, trial in trials
            if trial["block"] == "heat-04" and trial["profile"] in ("A", "D")}
    opens = pair["A"]["seed_opens"]["total"]
    iterations = pair["A"]["accepted_solve_iterations"]["total"]
    if opens != pair["D"]["seed_opens"]["total"] or iterations != pair["D"]["accepted_solve_iterations"]["total"]:
        raise ValueError("repetition 4 no longer supports the illustrated comparison")
    copy_delta = pair["D"]["logical_copy_bytes"]["total"] - pair["A"]["logical_copy_bytes"]["total"]
    job_delta = pair["D"]["jobs"]["total"] - pair["A"]["jobs"]["total"]
    notes = [
        "PETSc heat. Each profile contains five assigned trials, with repetitions 1–5 ordered from top to bottom in every column.",
        f"Slurm accepted no job in {no_job} of the {len(trials)} trials. Solver iterations sum work across all grids, counting each solve once.",
        f"In repetition 4, A and D each recorded {opens} seed opens and {iterations} solver iterations. The D − A difference was {copy_delta:+,} bytes",
        f"of preparation copies and {job_delta:+} accepted job.",
    ]
    return draw_profile_trials(trials, COLUMNS, STAGES, notes)


def main() -> None:
    dest = DEST.with_name("ambit_isc27_heat_profile_dotplot_stages")
    dest.parent.mkdir(parents=True, exist_ok=True)
    fig = build_figure()
    fig.savefig(dest.with_suffix(".pdf"), metadata={"Title": "PETSc heat resource activity by assigned worker access profile"})
    fig.savefig(dest.with_suffix(".png"), dpi=250)
    plt.close(fig)


if __name__ == "__main__":
    main()
