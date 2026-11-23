"""The prospective observer must change only its five pinned artifacts."""
import json
from pathlib import Path

import pytest

from src.ambit.noaa_fixed_b_qualification import CANDIDATE, verify_delta, complete_phase, check_assignment

ROOT = Path(__file__).resolve().parents[2]
OLD = 'obs-stage-20261121-worker-profiles-001'
NEW = 'obs-stage-20261123-noaa-b-001'


def pair(host='white-lion-login'):
    old_id = 'b'*64
    roles = {role:'0'*64 for role in [*CANDIDATE,'process_bpf']}
    profile = {'filesystem_capture_cgroup':'/sys/fs/cgroup/ambit-noaa-'+OLD,'storage':{'workers':2}}
    for role in roles:
        if role!='runtime.pyz':
            profile[role]=f'/opt/ambit/slurm-observer/{old_id}/{role}'
            profile[role+'_sha256']=roles[role]
    prior = dict(release_id=old_id,artifacts=roles,capture_profile=profile,
                 plugstack=f'optional /opt/ambit/slurm-observer/{old_id}/observer.so')
    new_id = 'a'*64
    current = json.loads(json.dumps(prior).replace(prior['release_id'], new_id))
    for role, pin in CANDIDATE.items():
        current['artifacts'][role] = pin
        if role+'_sha256' in current['capture_profile']:
            current['capture_profile'][role+'_sha256'] = pin
    return prior, current


@pytest.mark.parametrize('field', ['runtime.pyz', 'filesystem_capture_cgroup', 'storage', 'other-role'])
def test_only_reviewed_changes(field):
    old, new = pair()
    verify_delta(old,new,'white-lion-login')
    if field=='runtime.pyz':
        new['artifacts'][field] = '0'*64
    elif field=='other-role':
        new['artifacts']['process_bpf'] = '1'*64
    else:
        new['capture_profile'][field] = 'changed'
    with pytest.raises(ValueError):
        verify_delta(old,new,'white-lion-login')


def test_stage_selection_cannot_be_switched(tmp_path):
    bundle = dict(stage=OLD)
    assert check_assignment(tmp_path,bundle)==OLD
    with pytest.raises(ValueError):
        check_assignment(tmp_path,dict(bundle,stage=NEW))
    with pytest.raises(ValueError):
        check_assignment(tmp_path,dict(bundle,observer_target={'stage':NEW}))


def test_historical_partial_rank_negative_control():
    historical=ROOT/'temp/ambit-worker-profiles-noaa-rf002/qualification-v03.json'
    if not historical.exists():
        pytest.skip('requires the retained White Lion negative control')
    q=json.loads(historical.read_bytes())
    net=q['cases']['login-fetch']['network']
    assert not complete_phase(net['science_network'],'14880')
    assert not complete_phase(net['policy_probe'],'14880')


def test_complete_and_duplicate_instead_of_missing_rank():
    full=dict(observed={'connect_records':0})
    full.update(covered_ranks=[['14880',i] for i in range(8)],unavailable_ranks=[],
                whole_trial=full['observed'],unresolved_allocation=False)
    assert complete_phase(full,'14880')
    full['covered_ranks'][3]=full['covered_ranks'][2]
    assert not complete_phase(full,'14880')


def test_outcome_requires_measurement_before_count_agreement():
    from src.ambit.noaa_fixed_b_qualification import classification
    assert classification(True,True)=='qualified'
    assert classification(True,False)=='observed discrepancy with complete coverage'
    assert classification(False,True)=='incomplete measurement'
    assert classification(False,False)=='incomplete measurement'
