"""Count witnessed Slurm launches for the campaign without inferring an origin."""
from __future__ import annotations

from collections import Counter
from pathlib import PurePosixPath

# These forms cover the prepared fixtures. Unrecognized options leave subtype unknown.
_VALUE_OPTIONS = {
    "--nodes", "--ntasks", "--ntasks-per-node", "--nodelist", "--cpus-per-task",
    "--mpi", "--cpu-bind", "--distribution", "--chdir", "--time", "--mem",
    "--partition", "--account", "--output", "--error", "--export", "--job-name",
    "-N", "-n", "-c", "-w", "-D", "-t", "-p", "-A", "-o", "-e", "-J",
}
_FLAG_OPTIONS = {"--exclusive", "--overlap", "--quiet", "--verbose", "--pty", "-Q", "-v"}


def launcher_kind(filename: str, argv: list[str] | None) -> str | None:
    name = PurePosixPath(filename).name
    if name in {"sbatch", "salloc"}:
        return name
    if name != "srun":
        return None
    if not argv:
        return "srun_unknown_jobid"
    skip_value = False
    for argument in argv[1:]:
        if skip_value:
            skip_value = False
            continue
        if argument == "--" or not argument.startswith("-"):
            break
        option, joined, val = argument.partition("=")
        if option == "--jobid":
            return "srun_with_jobid"
        if option in _VALUE_OPTIONS:
            skip_value = not joined
        elif (len(option) > 2 and option[:2] in _VALUE_OPTIONS and option[1] != "-"):
            continue
        elif option not in _FLAG_OPTIONS or joined:
            return "srun_unknown_jobid"
    if skip_value:
        return "srun_unknown_jobid"
    return "srun_without_jobid"


def review_launcher_counts(rows: list[dict], *, complete: bool) -> dict:
    by_exec = {}
    counts = {"attributed": Counter(), "unresolved_origin": Counter()}
    unmatched = set()
    missing_coverage = 0
    for row in rows:
        kind = launcher_kind(row["filename"], row["argv"])
        if kind is None:
            continue
        key = row["host"], row["boot"], row["sequence"]
        if key in by_exec:
            if row != by_exec[key]:
                raise ValueError(f"conflicting Slurm launch evidence for {key}")
            continue
        by_exec[key] = row
        counts["attributed" if row["call"] else "unresolved_origin"][kind] += 1
        if row["binding"] != "unique":
            if row["operations"] is None:
                missing_coverage += 1
            else:
                unmatched.update(tuple(operation) for operation in row["operations"])
    return dict(**{key: dict(counter) for key, counter in counts.items()}, complete_exec_coverage=complete,
                observed_unattributed_operations=len(unmatched), missing_operation_coverage=missing_coverage)
