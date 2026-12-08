from src.ambit.isc_e1a_binding import argv_fields
from src.ambit.isc_e2b_gate import submission_plan


def test_scoped_submission_preserves_the_slurm_options_and_e1_identity() -> None:
    options = [
        "--parsable", "--exclusive", "--nodes=1", "--export=NIL",
        "--reservation=ambit-e2-20261205", "--job-name=pilot", "--chdir=/work",
        "--output=/work/log",
    ]
    ordinary, header = submission_plan(options, "/work/job.sh", scoped=False)
    assert ordinary[1:-1] == options and header == ""
    scoped, header = submission_plan(options, "/work/job.sh", scoped=True)
    identity = argv_fields(tuple(scoped))
    assert identity == dict(name="pilot", command="/work/job.sh", workdir="/work", dependency=None)
    archived_options = [row.removeprefix("#SBATCH ") for row in header.splitlines()]
    assert sorted(scoped[1:-1] + archived_options) == sorted(options)
