"""Reproduce the grouped NOAA figure with python -m docs.ambit.figures.noaa_profile_dotplot."""
from __future__ import annotations

from .noaa_observable_dotplot import DEST, OBSERVABLES, load_trials
from .profile_dotplot import Column, draw_profile_trials
import matplotlib.pyplot as plt
from matplotlib.figure import Figure


COLUMN_LABELS = {
    # Each entry gives the observable, the scaled unit (if any), and the power of ten.
    "logical_copy_bytes": ("Logical copy volume", "bytes", 6),
    "login_dns_queries": ("DNS\nqueries", "", 0),
    "jobs": ("Accepted\njobs", "", 0),
    "worker_stage_distinct_proxy_connections_carrying_data": ("Proxy\nconnections", "", 0),
    "worker_stage_positive_receives": ("Positive receives", "events", 3),
    "worker_acquisitions": ("Dated inputs\nacquired", "", 0),
}
STAGE_GROUPS = (
    ("Input preparation", "Processes on the submission host", 0, 1),
    ("Job submission", "Slurm scheduler", 2, 2),
    ("Scientific execution", "Worker processes on compute nodes", 3, 5),
)


def build_figure() -> Figure:
    trials, unresolved = load_trials()
    pair = {trial["profile"]: trial["metrics"] for _, trial in trials
            if trial["block"] == "noaa-05" and trial["profile"] in ("C", "D")}
    sockets_key = "worker_stage_distinct_proxy_connections_carrying_data"
    receives_key = "worker_stage_positive_receives"
    connections = pair["D"][sockets_key]["total"]
    before, after = (pair[p][receives_key]["total"] for p in ("D", "C"))
    if connections is None or pair["C"][sockets_key]["total"] != connections or None in (before, after):
        raise ValueError("the illustrated connection and receive comparison requires review")
    delta = format(after-before, "+,d").replace("-", "−")
    notes = [
        "NOAA resource activity across 20 assigned trials. Within each profile, repetitions 1–5 run from top to bottom",
        "in the same order across all six columns. A right arrow marks a lower bound. Worker counts cover scientific execution.",
        f"In repetition 5, D and C each used {connections:,} proxy connections and recorded {before:,} and {after:,} receive events, respectively (Δ = {delta}).",
    ]
    unresolved_rows = [(trial["profile"], int(trial["block"].rsplit("-", 1)[1]))
                       for key, trial in trials if key in unresolved]
    if unresolved_rows != [("C", 2), ("C", 3)]:
        raise ValueError("the policy coverage note requires review")
    notes.append("Worker mount verification was incomplete in repetitions 2 and 3 of profile C.")
    columns = []
    for obs in OBSERVABLES:
        heading, unit, exponent = COLUMN_LABELS[obs.key]
        columns.append(Column(obs.key, heading, obs.marker, obs.ticks, unit, exponent))
    return draw_profile_trials(trials, tuple(columns), STAGE_GROUPS, notes)


def main() -> None:
    fig = build_figure()
    dest = DEST.with_name("ambit_isc27_noaa_profile_dotplot_stages")
    dest.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(dest.with_suffix(".pdf"), metadata={"Title": "NOAA resource activity by assigned worker access profile"})
    fig.savefig(dest.with_suffix(".png"), dpi=250)
    plt.close(fig)


if __name__ == "__main__":
    main()
