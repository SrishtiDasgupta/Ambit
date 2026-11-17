"""Pair preparation declares experiments; it never authorizes Slurm launches."""
from datetime import datetime,timezone
from pathlib import Path

import pytest

from src.ambit import lammps_paired_diagnostic as pair
from tests.ambit.test_lammps_paired_diagnostic import configuration


def passive_configuration():
    old=configuration(); sources=dict(old['sources']); sources.pop('registration')
    sources['passive-hook']={'path':'/opt/ambit/slurm-observer/'+ 'a'*64 +'/observer.so','sha256':'b'*64}
    return dict(old,schema_version='ambit.lammps-paired-diagnostic-config/v0.2',sources=sources)


def test_new_pair_uses_identical_capabilities_without_installed_registration_binary():
    cfg=passive_configuration(); pair.validate_configuration(cfg)
    documents=pair.build_documents(cfg)
    assert set(documents)=={'deterministic-launch.json','agentic-launch.json',
        'deterministic-command-environment.json','agentic-command-environment.json'}
    assert 'registration' not in cfg['sources']
    for value in documents.values():
        assert b'register-run' not in value and b'--ambit-' not in value
        assert cfg['sources']['passive-hook']['path'].encode() not in value


def test_metadata_plans_are_intent_only_without_workload_executable_allowlists():
    cfg=passive_configuration()
    now=datetime(2026,11,17,12,0,tzinfo=timezone.utc)
    plans=pair.observation_run_plans(cfg,now=now)
    assert len(plans)==2 and plans[0].run_id!=plans[1].run_id
    for plan in plans:
        assert plan.created_at_utc==now and (plan.expires_at_utc-now).total_seconds()==7200
        assert plan.execution_uid==cfg['execution_uid']
        assert plan.schema_version=='ambit.production-native-run-plan/v0.3'
        assert plan.workload_image_sha256 is None and plan.workload_command_argv_sha256s is None
        assert plan.apptainer_executable_sha256s is None
        assert len(plan.attempts)==2


def test_legacy_pair_cannot_be_started_or_prepared_with_the_new_live_path(monkeypatch):
    calls=[]
    monkeypatch.setattr(pair.os,'geteuid',lambda:0)
    monkeypatch.setattr(pair,'_trusted_file',lambda *a,**k:calls.append(a))
    with pytest.raises(ValueError,match='passive.*generation'): pair.prepare(configuration())
    with pytest.raises(ValueError,match='passive.*generation'): pair.run(configuration())
    assert calls==[]


def test_new_pair_cannot_silently_reintroduce_registration_source():
    cfg=passive_configuration(); cfg['sources']['registration']={'path':'/old/service','sha256':'a'*64}
    with pytest.raises(ValueError): pair.validate_configuration(cfg)
