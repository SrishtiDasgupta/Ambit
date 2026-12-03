"""Reproduce the ensemble figure with python -m docs.ambit.figures.gr4j_profile_dotplot."""
from __future__ import annotations

from .noaa_observable_dotplot import DEST, load_trials
from .profile_dotplot import Column, draw_profile_trials
import matplotlib.pyplot as plt
from matplotlib.figure import Figure


COLUMNS = (
    Column("copied_bytes", "Forcing-file copy volume", "o", (0, 2_000_000, 4_000_000, 6_000_000), "bytes", 6),
    Column("jobs", "Accepted\njobs", "s", (0, 1, 2, 3, 4, 5)),
    Column("forcing_opens", "Successful forcing-file\nopens", "^", (0, 1, 2, 3, 4)),
)
STAGES = (
    ("Input preparation", "Processes on the submission host", 0, 0),
    ("Job submission", "Slurm scheduler", 1, 1),
    ("Ensemble member computation", "Worker processes on compute nodes", 2, 2),
)


def build_figure() -> Figure:
    trials, _ = load_trials("ensemble")
    pair = {trial["profile"]: trial for _, trial in trials if trial["block"] == "ensemble-01"}
    members = ("m1", "m2", "m3", "m4")
    for profile, role, groups in (
        ("A", "project", [members]),
        ("D", "staged", [(member,) for member in members]),
    ):
        trial = pair[profile]
        entries = trial["metrics"]["forcing_opens"]["entries"]
        if sorted(tuple(sorted(e["units"])) for e in entries) != groups:
            raise ValueError(f"member links in profile {profile} no longer support the caption")
        if any(trial["units"][member]["roles"] != [role] for member in members):
            raise ValueError(f"input sources in profile {profile} no longer support the caption")

    a, d = (pair[p]["metrics"] for p in ("A", "D"))
    copied = a["copied_bytes"]["total"]
    if copied is None or copied != d["copied_bytes"]["total"]:
        raise ValueError("the illustrated trials require equal, exact logical copy volumes")
    notes = [
        "GR4J hydrology ensemble. Repetitions 1–5 run from top to bottom within each profile. Members use a common weather input.",
        f"In repetition 1, A and D each copied {copied:,} bytes. Slurm accepted {a['jobs']['total']} job under A and {d['jobs']['total']} under D.",
        "In A, one open of the project file served all four members. In D, each member opened the staged file separately.",
    ]
    return draw_profile_trials(trials, COLUMNS, STAGES, notes)


def main() -> None:
    dest = DEST.with_name("ambit_isc27_gr4j_profile_dotplot_stages")
    dest.parent.mkdir(parents=True, exist_ok=True)
    fig = build_figure()
    fig.savefig(dest.with_suffix(".pdf"), metadata={"Title": "GR4J ensemble resource activity by assigned worker access profile"})
    fig.savefig(dest.with_suffix(".png"), dpi=250)
    plt.close(fig)


if __name__ == "__main__":
    main()
