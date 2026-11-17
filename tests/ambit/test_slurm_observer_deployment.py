"""The selected AMBIT stack must be observation-only before a new trial starts."""
import hashlib
import os
from pathlib import Path

import pytest

from src.ambit.slurm_observer_deployment import optional_stack,require_optional_stack,read_active_stack


PLUGIN=Path('/opt/ambit/slurm-observer' + '/' + 'a'*64 + '/observer.so')


def test_stack_has_one_optional_notice_hook_and_no_execution_helper():
    payload=optional_stack(PLUGIN)
    assert payload==('optional '+str(PLUGIN)+' notice-socket=/run/ambit-slurm-observer/s\n').encode()
    assert require_optional_stack(payload,PLUGIN)==hashlib.sha256(payload).hexdigest()
    assert b'helper=' not in payload and b'event-socket=' not in payload


@pytest.mark.parametrize('payload',[b'',b'required /old/ambit.so\n',
    b'include /some/other/config\n',b'optional /different/plugin.so notice-socket=/run/ambit-slurm-observer/s\n'])
def test_old_or_ambiguous_stack_is_rejected_before_work(payload):
    with pytest.raises(ValueError): require_optional_stack(payload,PLUGIN)
    with pytest.raises(ValueError): require_optional_stack(optional_stack(PLUGIN)+payload+b'\n',PLUGIN)


@pytest.mark.parametrize('path',['relative.so','/opt/ambit/../observer.so',
    '/opt/ambit/slurm-observer/'+ 'a'*64 +'/observer.so required /evil.so',
    '/opt/ambit/slurm-observer/'+ 'a'*64 +'/observer.so\n'])
def test_plugin_name_cannot_inject_configuration(path):
    with pytest.raises(ValueError): optional_stack(Path(path))


def test_reading_actual_stack_is_read_only_and_rejects_aliases_or_wrong_custody(tmp_path):
    path=tmp_path/'plugstack.conf'; payload=optional_stack(PLUGIN)
    path.write_bytes(payload); path.chmod(0o444)
    before=(path.read_bytes(),path.stat().st_mtime_ns)
    assert read_active_stack(path,trusted_uid=os.geteuid())==payload
    assert (path.read_bytes(),path.stat().st_mtime_ns)==before
    path.chmod(0o644)
    with pytest.raises(ValueError): read_active_stack(path,trusted_uid=os.geteuid())
    path.chmod(0o444)
    alias=tmp_path/'alias'; alias.symlink_to(path)
    with pytest.raises((OSError,ValueError)): read_active_stack(alias,trusted_uid=os.geteuid())
    os.link(path,tmp_path/'hardlink')
    with pytest.raises(ValueError): read_active_stack(path,trusted_uid=os.geteuid())
