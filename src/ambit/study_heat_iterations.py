"""Resolve a collective PETSc iteration count from a report or terminal rank stacks."""
import re
from collections import Counter, defaultdict
from collections.abc import Iterable

FRAME = re.compile(r"^\[(\d+)\]PETSC ERROR: #(\d+) ([^ ]+) at (.+):(\d+)\s*$", re.M)
ABORT = re.compile(r"^Abort\(98\) on node (\d+) \(rank 0 in comm \d+\): application called MPI_Abort\(MPI_COMM_SELF, 98\)", re.M)
MPI_ERROR = re.compile(r"^\[(\d+)\]PETSC ERROR: MPI error \d+ File does not exist, error stack:", re.M)
LOAD = ("LoadGuess()", "/new/field_io.h", 51)
MAIN = ("main()", "/new/heat.c", 132)


def iteration_answer(reported: int | None, stderr: str, ranks: Iterable[int], *,
                     binding: bool, failed: bool) -> dict:
    if type(reported) is int and reported >= 0:
        return dict(value=reported, basis="reported")
    if not binding or not failed:
        return dict(value=None, basis="unresolved", reason="missing job, executable or terminal failure binding")
    expected_ranks = set(ranks)
    frames = defaultdict(list)
    for rank, ordinal, function, path, line in FRAME.findall(stderr):
        frames[int(rank)].append((int(ordinal), (function, path, int(line))))
    terminal_ranks = Counter(map(int, ABORT.findall(stderr)))
    mpi_ranks = Counter(map(int, MPI_ERROR.findall(stderr)))
    expected = Counter(expected_ranks)
    if (not expected_ranks or set(frames) != expected_ranks or terminal_ranks != expected or mpi_ranks != expected
            or "MPI_File_open(" not in stderr or "filename=/shared-project/seed.petsc," not in stderr
            or any([frame for _, frame in sorted(stack) if frame[0] in {"LoadGuess()", "main()"}]
                   != [LOAD, MAIN] or any("KSPSolve" in frame[0] for _, frame in stack)
                   for stack in frames.values())):
        return dict(value=None, basis="unresolved", reason="complete unique pre-solver terminal stacks unavailable")
    return dict(value=0, basis="verified-pre-solver-zero", ranks=sorted(expected_ranks),
                terminal_frames=[list(LOAD), list(MAIN)])


def sum_iterations(jobs: dict[str, dict]) -> dict:
    counts = [row["value"] for row in jobs.values()]
    subtotal = sum(n for n in counts if n is not None)
    return dict(subtotal=subtotal, total=None if None in counts else subtotal)
