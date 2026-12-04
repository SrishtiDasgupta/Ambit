import pytest

from src.ambit.isc_scenario_controls import (
    child_submission, parent_submission, parse_job_id, verify_detached_times,
)


def test_parent_and_child_are_bounded_to_the_same_control_node():
    parent = parent_submission()
    child = child_submission("15199")
    for command in (parent, child):
        assert command[0] == "/usr/bin/sbatch"
        assert "--parsable" in command
        assert "--nodelist=white-lion-node4" in command
        assert "--nodes=1" in command
        assert "--ntasks=1" in command
        assert "--time=00:02:00" in command
        assert "--export=NIL" in command
    assert "--dependency=afterok:15199" in child
    assert not any(arg.startswith("--dependency") for arg in parent)
    with pytest.raises(ValueError):
        child_submission("15199;another-command")


@pytest.mark.parametrize("stdout,expected", [("15199\n","15199"),("15199;white-lion\n","15199")])
def test_parsable_slurm_reply(stdout, expected):
    assert parse_job_id(stdout) == expected
    with pytest.raises(ValueError):
        parse_job_id("15199\n15200\n")


def test_detached_copy_must_finish_after_the_call_returns():
    result = verify_detached_times({"dispatch_ns":1,"return_ns":3},{"begin_ns":2,"end_ns":4})
    assert result["finishes_after_return"]
    assert not verify_detached_times({"dispatch_ns":1,"return_ns":5},
                                     {"begin_ns":2,"end_ns":4})["finishes_after_return"]
    with pytest.raises(ValueError):
        verify_detached_times({"dispatch_ns":3,"return_ns":8},{"begin_ns":2,"end_ns":4})
