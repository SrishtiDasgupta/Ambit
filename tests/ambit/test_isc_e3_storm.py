from pathlib import Path

import pytest

from src.ambit.isc_e3_storm import ASSIGNMENTS, overlap, operator, schedule
from src.ambit.isc_e3_storm_site import LOGIN, ORIGIN, directives, names, submit_argv
from src.ambit.isc_e1a_binding import argv_fields


def test_storm_schedule_preserves_equal_origins_and_the_frozen_count():
    rows = schedule(operator.load(ASSIGNMENTS)["e3_submission_storm"])
    assert len(rows) == 9
    assert sum(row["concurrency"] for row in rows) == 480
    assert len(set(name for row in rows for origin in ("login", "worker")
                   for name in names(row["label"], origin, row["concurrency"] // 2))) == 480


def test_storm_hold_is_in_script_and_e1_arguments_keep_their_qualified_form():
    work = Path("/nfshome/fixture")
    label = "isc-e3c-100-1-login01"
    argv = tuple(submit_argv(work, label))
    assert argv_fields(argv) == dict(command=str(work / (label + ".sbatch")), name=label,
                                     workdir=str(work), dependency=None)
    assert "--hold" not in argv
    assert "#SBATCH --hold\n" in directives(work, ORIGIN, "01:00", label, hold=True)


def test_storm_peak_bounds_do_not_assume_guest_clocks_are_identical():
    rows = [
        dict(host=LOGIN, native_exec_boot_ns=1_000_000, native_exit_boot_ns=2_000_000),
        dict(host=ORIGIN, native_exec_boot_ns=9_000_000, native_exit_boot_ns=9_700_000),
    ]
    result = overlap(rows, dict(send_ns=1_550_000, remote_release_ns=9_000_000, receive_ns=2_300_000))
    assert result["observed_peak_min"] == 1
    assert result["observed_peak_max"] == 2


def test_storm_schedule_rejects_an_incomplete_matrix():
    with pytest.raises(ValueError):
        schedule(operator.load(ASSIGNMENTS)["e3_submission_storm"][:-1])
