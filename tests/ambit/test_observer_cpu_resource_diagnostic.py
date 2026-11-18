"""Read-only resource parsing; fixtures do not establish cluster capacity."""
import importlib.util
import os
from pathlib import Path

import pytest


SOURCE = Path(__file__).resolve().parents[2] / 'deploy/ansible/files/observer_cpu_resource_diagnostic_v01.py'
spec = importlib.util.spec_from_file_location('observer_cpu_resources', SOURCE)
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


def test_cpu_masks_preserve_logical_membership_without_claiming_exclusivity():
    assert probe.cpu_ids('0-2,4,7-8\n') == [0, 1, 2, 4, 7, 8]
    assert probe.cpu_ids('') == []


@pytest.mark.parametrize('value', ['0-999999999', '2-0', '../cpu', '1,,2', '-1', '1,1'])
def test_unsupported_or_unbounded_cpu_masks_are_refused(value):
    with pytest.raises(ValueError):
        probe.cpu_ids(value)


def test_cgroup_membership_includes_all_ancestor_limits():
    membership = '0::/user.slice/session-1.scope\n'
    mount = '31 22 0:29 / /sys/fs/cgroup rw,nosuid - cgroup2 cgroup rw\n'
    assert probe.cgroup_ancestry(membership, mount) == [
        '/sys/fs/cgroup/user.slice/session-1.scope', '/sys/fs/cgroup/user.slice', '/sys/fs/cgroup']


@pytest.mark.parametrize('membership,mount', [
    ('0::/a/../b\n', '31 22 0:29 / /sys/fs/cgroup rw - cgroup2 cgroup rw'),
    ('1:cpu:/a\n', '31 22 0:29 / /sys/fs/cgroup rw - cgroup2 cgroup rw'),
    ('0::/a\n', '31 22 0:29 /subtree /sys/fs/cgroup rw - cgroup2 cgroup rw'),
    ('0::/a\n0::/b\n', '31 22 0:29 / /sys/fs/cgroup rw - cgroup2 cgroup rw'),
])
def test_unsupported_cgroup_views_remain_explicit(membership, mount):
    with pytest.raises(ValueError):
        probe.cgroup_ancestry(membership, mount)


def test_reads_are_bounded_preserve_missing_state_and_refuse_aliases(tmp_path):
    original = tmp_path / 'original'
    original.write_bytes(b'200000 100000\n')
    before = original.stat()
    assert probe.read_file(original)['text'] == '200000 100000\n'
    assert original.read_bytes() == b'200000 100000\n'
    after = original.stat()
    assert (before.st_size, before.st_mtime_ns, before.st_mode) == (
        after.st_size, after.st_mtime_ns, after.st_mode)
    assert probe.read_file(tmp_path / 'missing')['available'] is False
    assert probe.read_file(original, maximum=4)['available'] is False
    alias = tmp_path / 'alias'
    alias.symlink_to(original)
    assert probe.read_file(alias)['available'] is False
    fifo = tmp_path / 'fifo'
    os.mkfifo(fifo)
    assert probe.read_file(fifo)['available'] is False
