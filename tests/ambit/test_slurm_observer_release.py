"""Real release files and pins; staging never activates Slurm or starts collectors."""
import hashlib
import json
import os
import subprocess
import sys

import pytest

from src.ambit.slurm_observer_release import (
    ARTIFACTS, build_release, stage_release, verify_release,
)


def inputs(tmp_path):
    incoming = tmp_path / 'incoming'
    incoming.mkdir()
    pins = {}
    for role in ARTIFACTS:
        payload = ('fixture-only:' + role).encode()
        path = incoming / role
        path.write_bytes(payload)
        path.chmod(0o444)
        pins[role] = hashlib.sha256(payload).hexdigest()
    parent = tmp_path / 'releases'
    parent.mkdir()
    return incoming, parent, pins


def test_runtime_changes_release_identity_even_when_native_hook_is_unchanged(tmp_path):
    _, _, pins = inputs(tmp_path)
    first = build_release(pins)
    pins['runtime.pyz'] = 'f' * 64
    second = build_release(pins)
    assert first['release_id'] != second['release_id']
    assert first['artifacts']['observer.so'] == second['artifacts']['observer.so']
    assert first['capture_profile']['capture_cgroup'] == '/sys/fs/cgroup'
    assert first['capture_profile']['dns_server_port'] == 53
    assert 'required ' not in first['plugstack']


def test_actual_release_copies_are_independent_and_can_be_verified_read_only(tmp_path):
    incoming, parent, pins = inputs(tmp_path)
    result = stage_release(incoming, parent, pins, trusted_uid=os.geteuid())
    path = parent / result['release_id']
    before = {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in path.iterdir()}
    assert verify_release(path, trusted_uid=os.geteuid()) == result
    assert before == {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in path.iterdir()}
    for role in ARTIFACTS:
        assert (path / role).stat().st_ino != (incoming / role).stat().st_ino
    assert json.loads((path / 'capture-profile.json').read_bytes()) == result['capture_profile']
    with pytest.raises(FileExistsError):
        stage_release(incoming, parent, pins, trusted_uid=os.geteuid())
    assert before == {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in path.iterdir()}


def test_long_recording_duration_has_a_distinct_identity_and_replays_from_actual_files(tmp_path):
    incoming,parent,pins=inputs(tmp_path)
    ordinary=build_release(pins)
    assert ordinary==build_release(pins,maximum_seconds=7200)
    result=stage_release(incoming,parent,pins,trusted_uid=os.geteuid(),maximum_seconds=21600)
    assert result['release_id']!=ordinary['release_id']
    assert result['capture_profile']['maximum_seconds']==21600
    assert verify_release(parent/result['release_id'],trusted_uid=os.geteuid())==result
    from src.ambit.lammps_paired_diagnostic import controller_profiles_from_release
    assert set(controller_profiles_from_release(result))=={'process','filesystem','executable','network'}


@pytest.mark.parametrize('duration',[True,0,-1,86401,'21600'])
def test_recording_duration_rejects_invalid_values_before_staging(tmp_path,duration):
    _,_,pins=inputs(tmp_path)
    with pytest.raises(ValueError,match='duration'):
        build_release(pins,maximum_seconds=duration)


@pytest.mark.parametrize('problem', ['changed', 'missing', 'symlink', 'hardlink'])
def test_bad_incoming_artifact_never_publishes_a_release(tmp_path, problem):
    incoming, parent, pins = inputs(tmp_path)
    path = incoming / 'filesystem_bpf'
    path.chmod(0o644)
    if problem == 'changed':
        path.write_bytes(b'changed')
    elif problem == 'hardlink':
        os.link(path, tmp_path / 'alias')
    else:
        path.unlink()
        if problem == 'symlink':
            path.symlink_to(incoming / 'process_bpf')
    with pytest.raises((OSError, ValueError)):
        stage_release(incoming, parent, pins, trusted_uid=os.geteuid())
    assert list(parent.iterdir()) == []


def test_resealed_profile_cannot_select_other_capture_scope_or_budget(tmp_path):
    incoming, parent, pins = inputs(tmp_path)
    result = stage_release(incoming, parent, pins, trusted_uid=os.geteuid())
    path = parent / result['release_id'] / 'capture-profile.json'
    value = json.loads(path.read_bytes())
    value['capture_cgroup'] = '/sys/fs/cgroup/selected-workflow'
    path.chmod(0o644)
    path.write_text(json.dumps(value, sort_keys=True, separators=(',', ':')) + '\n')
    path.chmod(0o444)
    with pytest.raises(ValueError, match='release file'):
        verify_release(path.parent, trusted_uid=os.geteuid())


def test_partial_publication_is_retained_but_never_admitted_or_reused(tmp_path, monkeypatch):
    incoming, parent, pins = inputs(tmp_path)
    real_fsync = os.fsync
    def fail_first_file_sync(fd):
        if os.fstat(fd).st_size:
            raise OSError('injected storage failure')
        return real_fsync(fd)
    with monkeypatch.context() as patch:
        patch.setattr(os, 'fsync', fail_first_file_sync)
        with pytest.raises(OSError, match='storage failure'):
            stage_release(incoming, parent, pins, trusted_uid=os.geteuid())
    destination = parent / build_release(pins)['release_id']
    retained = {p.name: p.read_bytes() for p in destination.iterdir()}
    assert retained and 'release.json' not in retained
    with pytest.raises(FileNotFoundError):
        verify_release(destination, trusted_uid=os.geteuid())
    with pytest.raises(FileExistsError):
        stage_release(incoming, parent, pins, trusted_uid=os.geteuid())
    assert retained == {p.name: p.read_bytes() for p in destination.iterdir()}


@pytest.mark.parametrize('problem', ['missing', 'extra', 'invalid-pin'])
def test_closed_roles_prevent_silent_sensor_fallback(tmp_path, problem):
    _, _, pins = inputs(tmp_path)
    if problem == 'missing':
        del pins['filesystem_collector']
    elif problem == 'extra':
        pins['permission-producer'] = 'a' * 64
    else:
        pins['runtime.pyz'] = 'bad'
    with pytest.raises(ValueError):
        build_release(pins)


def test_release_cli_is_importable_from_actual_complete_observer_archive(tmp_path):
    from pathlib import Path
    from src.ambit.slurm_observer_zipapp import build_slurm_observer_zipapp
    archive = tmp_path / 'runtime.pyz'
    build_slurm_observer_zipapp(Path(__file__).resolve().parents[2], archive)
    result = subprocess.run([sys.executable, '-I', '-S', '-c',
        'import runpy,sys; sys.path.insert(0,sys.argv.pop(1)); '
        'runpy.run_module("src.ambit.slurm_observer_release",run_name="__main__")',
        str(archive), '--help'], cwd=tmp_path, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    assert '--incoming' in result.stdout and '--pins' in result.stdout
    assert '--filesystem-ring-capacity-bytes' in result.stdout
