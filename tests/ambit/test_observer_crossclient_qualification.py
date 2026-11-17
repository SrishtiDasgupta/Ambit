"""Execute the actual native calibration program with real local subprocesses.

Portable multi-process checks do not establish cross-host NFS lock behavior.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest
import yaml

from src.ambit.slurm_observer_zipapp import build_slurm_observer_zipapp


ROOT=Path(__file__).resolve().parents[2]
PLAY=ROOT/'deploy/ansible/slurm_observer_archive_crossclient_v01.yml'


@pytest.fixture(scope='module')
def runtime(tmp_path_factory):
    root=tmp_path_factory.mktemp('crossclient-runtime')
    path=root/'runtime.pyz'
    pin=build_slurm_observer_zipapp(ROOT,path)
    return path,pin


def command(runtime,parent,action,*,broken_locks=False,pin=None):
    code=yaml.safe_load(PLAY.read_text())[0]['vars']['observer_crossclient_code']
    if broken_locks:
        code=code.replace('import fcntl','import fcntl\nfcntl.flock=lambda *args: None',1)
    path,actual_pin=runtime
    return [sys.executable,'-I','-S','-c',code,str(path),pin or actual_pin,str(parent),
        'obs-cross-fixture-001',os.uname().nodename,action,str(os.geteuid())]


def run(runtime,parent,action,**kwargs):
    return subprocess.run(command(runtime,parent,action,**kwargs),capture_output=True,text=True,timeout=30)


@pytest.mark.parametrize('broken_locks',[False,True])
def test_actual_lock_barrier_detects_a_competing_client_and_refuses_false_qualification(runtime,tmp_path,broken_locks):
    parent=tmp_path/'archive';parent.mkdir(mode=0o700)
    prepared=run(runtime,parent,'prepare')
    assert prepared.returncode==0,prepared.stderr
    holder=subprocess.Popen(command(runtime,parent,'hold'),stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    try:
        contender=run(runtime,parent,'contend',broken_locks=broken_locks)
        stdout,stderr=holder.communicate(timeout=30)
        assert holder.returncode==0,(stdout,stderr)
        observed=json.loads(contender.stdout)
        assert observed['busy_lock_observed'] is (not broken_locks)
        assert contender.returncode==(65 if broken_locks else 0),contender.stderr
        if not broken_locks:
            published=run(runtime,parent,'publish')
            assert published.returncode==0,published.stderr
            checked=json.loads(published.stdout)
            assert checked['identical_publication_pass'] is True
            assert checked['conflicting_publication_refused'] is True
            verified=run(runtime,parent,'verify')
            assert verified.returncode==0,verified.stderr
            assert json.loads(verified.stdout)['single_link_final_files'] is True
        assert (parent/'obs-cross-fixture-001/same.json').read_bytes()==b'original-same-object'
    finally:
        if holder.poll() is None:holder.kill()
        holder.wait(timeout=5)


def test_wrong_runtime_pin_and_probe_reuse_never_modify_existing_evidence(runtime,tmp_path):
    parent=tmp_path/'archive';parent.mkdir(mode=0o700)
    wrong=run(runtime,parent,'prepare',pin='0'*64)
    assert wrong.returncode!=0
    assert list(parent.iterdir())==[]
    good=run(runtime,parent,'prepare')
    assert good.returncode==0,good.stderr
    source=parent/'obs-cross-fixture-001/same.json'
    before=hashlib.sha256(source.read_bytes()).hexdigest()
    repeated=run(runtime,parent,'prepare')
    assert repeated.returncode!=0
    assert hashlib.sha256(source.read_bytes()).hexdigest()==before
