from types import SimpleNamespace

import pytest

from docs.ambit.inspect_noaa_rank_exits import bound_exit


def test_require_exact_rank_and_native_exit_before_recovering_cancelled_worker():
    rank = (14967, 0, 3)
    exe = SimpleNamespace(tgid=20, boot_ns=15, cgroup_id=32, observed_argv=(b"worker",))
    intervals = {20: [(12, 55, rank), (70, 90, (14968, 0, 3))]}
    exits = {(20, 32, 55): 77}
    args = (20, 25, rank, (b"worker",), [exe], intervals, exits)
    assert bound_exit(*args) == (exe, 55, 77)
    with pytest.raises(ValueError):
        bound_exit(20, 25, (14967, 0, 4), *args[3:])
    with pytest.raises(ValueError):
        bound_exit(*args[:-1], {(20, 99, 55): 77})
    with pytest.raises(ValueError):
        bound_exit(*args[:4], [exe, exe], intervals, exits)
