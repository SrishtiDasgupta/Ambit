from src.ambit.study_heat_iterations import iteration_answer, sum_iterations


def stderr(ranks):
    return "\n".join(
        f"[{r}]PETSC ERROR: MPI error 1 File does not exist, error stack:\n"
        " MPI_File_open(comm=X, filename=/shared-project/seed.petsc, amode=2) failed\n"
        f"[{r}]PETSC ERROR: #7 LoadGuess() at /new/field_io.h:51\n"
        f"[{r}]PETSC ERROR: #8 main() at /new/heat.c:132\n"
        f"Abort(98) on node {r} (rank 0 in comm 16): application called MPI_Abort(MPI_COMM_SELF, 98) - process 0"
        for r in ranks)


def test_complete_pre_solver_failure():
    assert iteration_answer(None, stderr(range(8)), range(8), binding=True, failed=True)["value"] == 0


def test_unproven_pre_solver_failure():
    for text, bound in ((stderr(range(7)), True), (stderr([*range(8), 0]), True),
                        (stderr(range(8)), False), (stderr(range(8)).replace("heat.c:132", "heat.c:157"), True),
                        ("unlocated failure", True)):
        assert iteration_answer(None, text, range(8), binding=bound, failed=True)["value"] is None


def test_one_count_per_collective_and_successful_retry():
    failed = iteration_answer(None, stderr(range(8)), range(8), binding=True, failed=True)
    retry = iteration_answer(10, "", range(8), binding=True, failed=False)
    assert sum_iterations({"1": failed, "2": retry}) == {"subtotal": 10, "total": 10}
    assert sum_iterations({"1": {"value": None}, "2": retry}) == {"subtotal": 10, "total": None}
