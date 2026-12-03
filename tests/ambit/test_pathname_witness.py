from types import SimpleNamespace

import pytest

from src.ambit.pathname_witness import match_missing_open


def test_known_failure_requires_identity_name_and_absence_of_a_backing_object():
    call = dict(begin_ns=10, end_ns=40, pid=21, fd=-1, errno=2, path="/absent")
    fields = dict(entry_boot_ns=11, exit_boot_ns=35, pid=21, tgid=21, cgroup_id=8,
                  result=-2, result_errno=2, input_path=b"/absent", input_path_truncated=False,
                  object_enriched=False, inode=0)
    def observe(**change):
        return [(1, SimpleNamespace(**dict(fields, **change)))]
    assert match_missing_open(observe(), 8, call) == 1
    for change in [dict(input_path=b""), dict(result=-13), dict(cgroup_id=7), dict(pid=29),
                   dict(input_path_truncated=True), dict(inode=2), dict(exit_boot_ns=45)]:
        with pytest.raises(ValueError):
            match_missing_open(observe(**change), 8, call)
    with pytest.raises(ValueError):
        match_missing_open(observe() * 2, 8, call)
