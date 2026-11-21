import base64
from dataclasses import replace
import errno
import hashlib
import os
from pathlib import Path
import sys
import time

import pytest

from src.ambit import checkpoint_mount_observation as mounts
from src.ambit.filesystem_sensor_abi import encode_filesystem_open_record
from tests.ambit.test_filesystem_sensor_abi import raw_record


def policy():
    return {'path': '/job/checkpoint/restart.3', 'approved_directory': '/srv/checkpoint'}


def failed_open(path=b'/job/checkpoint/restart.3'):
    return encode_filesystem_open_record(replace(raw_record(result=-errno.ENOENT, enriched=False),
        input_path=path, input_path_status=len(path) + 1))


@pytest.mark.parametrize(('observed', 'approved_present', 'expected'), [
    ([1, 11], False, 'missing-from-approved-directory'),
    ([1, 12], True, 'different-directory-approved-file-present'),
    ([1, 11], True, 'unresolved'),
    ([1, 12], False, 'unresolved'),
])
def test_mount_diagnosis_compares_live_directory_and_approved_entry(observed, approved_present, expected):
    assert mounts.diagnose(observed, [1, 11], False, approved_present) == expected
    assert mounts.diagnose(observed, [1, 11], True, approved_present) == 'unresolved'


def test_records_only_the_configured_failed_open_and_checks_exact_source():
    raw = failed_open()
    unrelated = failed_open(b'/job/checkpoint/other')
    def disappeared(_event, _policy, _context):
        raise FileNotFoundError
    recorder = mounts.CheckpointMountRecorder(policy(), {'source_host': 'host', 'boot_id': 'boot'},
        observe=disappeared)
    recorder.ingest(unrelated + raw, 7)
    result = recorder.finish('stream')
    assert result['matched'] == 1
    observation, = result['observations']
    assert observation['ordinal'] == 8
    assert observation['event_sha256'] == hashlib.sha256(raw).hexdigest()
    assert observation['status'] == 'unavailable'
    assert observation['reason'] == 'worker-or-directory-unavailable'
    mounts.verify_observation_source(observation, raw, policy())
    with pytest.raises(ValueError, match='source'):
        mounts.verify_observation_source(result['observations'][0], unrelated, policy())


def test_replay_rejects_a_diagnosis_outside_the_process_sample_interval():
    raw = failed_open()
    def sampled(event, _policy, _context):
        return dict(status='sampled', process_start_ticks=1, mount_namespace_inode=2,
            observed_mount_id=3, mount_row_base64=base64.b64encode(b'3 1 0:1 / /job rw - tmpfs tmpfs rw').decode(),
            started_boottime_ns=event.exit_boot_ns + 1, finished_boottime_ns=event.exit_boot_ns + 2,
            visible_directory=[1, 11], approved_directory=[1, 12], visible_file_present=False,
            approved_file_present=True, diagnosis='different-directory-approved-file-present')
    event = mounts.select_failed_open(raw, policy()['path'].encode())
    raw = encode_filesystem_open_record(replace(event, pid=event.tgid))
    recorder = mounts.CheckpointMountRecorder(policy(), {'source_host': 'host', 'boot_id': 'boot'},
        observe=sampled)
    recorder.ingest(raw, 0)
    observation, = recorder.finish('stream')['observations']
    mounts.verify_observation_source(observation, raw, policy())
    with pytest.raises(ValueError, match='semantics'):
        mounts.verify_observation_source(dict(observation, finished_boottime_ns=event.exit_boot_ns - 1), raw, policy())


@pytest.mark.parametrize('path', ['/job/../restart.3', '/restart.3', '/job//restart.3', 'restart.3'])
def test_watch_rejects_paths_outside_a_single_directory(path):
    with pytest.raises(ValueError, match='checkpoint mount'):
        mounts.decode_policy(dict(policy(), path=path))


@pytest.mark.skipif(sys.platform != 'linux' or os.geteuid() != 0,
                    reason='live mount observation requires root on Linux')
def test_live_failing_process_view_distinguishes_missing_file_from_different_directory(tmp_path):
    approved = tmp_path / 'approved'
    other = tmp_path / 'other'
    approved.mkdir()
    other.mkdir()
    try:
        membership = mounts._cgroup_membership(Path('/proc/self/cgroup').read_bytes())
        cgroup_id = Path('/sys/fs/cgroup', membership.lstrip('/')).stat().st_ino
    except (OSError, mounts.ProductionRuntimeSubjectLinuxError):
        pytest.skip('test requires a host-visible, non-root cgroup v2 membership')
    context = dict(source_host=os.uname().nodename,
        boot_id=Path('/proc/sys/kernel/random/boot_id').read_text().strip())

    def sample(directory):
        path = directory / 'restart.3'
        started = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
        with pytest.raises(FileNotFoundError):
            path.open('rb')
        finished = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
        event = replace(raw_record(result=-errno.ENOENT, enriched=False), pid=os.getpid(), tgid=os.getpid(),
            cgroup_id=cgroup_id, entry_boot_ns=started, exit_boot_ns=finished)
        return mounts._observe(event, dict(path=str(path), approved_directory=str(approved)), context)

    assert sample(approved)['diagnosis'] == 'missing-from-approved-directory'
    (approved / 'restart.3').write_bytes(b'fixture')
    assert sample(other)['diagnosis'] == 'different-directory-approved-file-present'
