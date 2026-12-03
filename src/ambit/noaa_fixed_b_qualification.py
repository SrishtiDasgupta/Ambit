"""Checksummed deployment scope for the prospective fixed B socket qualification."""
from __future__ import annotations

import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import re

HISTORICAL = 'obs-stage-20261121-worker-profiles-001'
HOSTS = ('white-lion-login', *(f'white-lion-node{n}' for n in range(4, 8)))
BUILD = 'seqpacket-v03-20261123-001'
CANDIDATE = {
    'runtime.pyz': '8e8030c323f08ee271bd02da43d35d6f151669419732f1d926bfefd41f0e9d81',
    'network_connect_shutdown_collector': 'da21d261ead2aa68a529a68ce5f5c6bdf2917ac1e0b200ad4162a60f2f7f68fd',
    'network_lifecycle_transfer_collector': '209f9abee5c1fb332cbf162ef82ebc9efc3bd46095b6eff75a991842c00cb9c5',
    'network_connect_shutdown_bpf': '0cb41114871ea63148ff9f94bf679ffedb737bc93881392a4dd2addae8f32788',
    'network_lifecycle_transfer_bpf': '59e459b8d3ceac1ce080bb9a2a0d49f91f8e83679383ab06e322f52104fb1a9d',
}


def pin(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def verify_delta(prior: dict, target: dict, host: str, *, replacements: dict | None = None) -> None:
    old, new = prior['release_id'], target['release_id']
    if host not in HOSTS or old == new or not all(re.fullmatch('[0-9a-f]{64}', key) for key in (old, new)):
        raise ValueError('invalid replacement release identity')
    expected = deepcopy(prior)
    expected['release_id'] = new
    expected['plugstack'] = prior['plugstack'].replace('/'+old+'/', '/'+new+'/')
    profile = expected['capture_profile']
    scope = '/sys/fs/cgroup/'+('ambit-noaa-'+HISTORICAL if host == HOSTS[0] else 'system.slice/slurmstepd.scope')
    if profile.get('filesystem_capture_cgroup') != scope or profile.get('unix_socket_path_context',False):
        raise ValueError('previous instrument scope differs from fixed B')
    for role in expected['artifacts']:
        if role in profile:
            if profile[role] != f'/opt/ambit/slurm-observer/{old}/{role}':
                raise ValueError('unexpected collector path in predecessor')
            profile[role] = f'/opt/ambit/slurm-observer/{new}/{role}'
    for role, digest in (CANDIDATE if replacements is None else replacements).items():
        expected['artifacts'][role] = digest
        if role != 'runtime.pyz':
            profile[role+'_sha256'] = digest
    if expected != target:
        raise ValueError(f'{host}: target stage differs outside the pinned replacements')


def binding(root: Path, stage: str, previous: str, session: str | dict[str, str]) -> dict:
    if (not re.fullmatch(r'obs-stage-[a-z0-9-]{1,48}',stage) or stage==previous
            or not re.fullmatch(r'obs-stage-[a-z0-9-]{1,48}',previous)):
        raise ValueError('invalid candidate/predecessor scope')
    per_host = isinstance(session, dict)
    sessions = session if per_host else dict.fromkeys(HOSTS, session)
    if set(sessions)!=set(HOSTS) or not all(
            isinstance(value,str) and re.fullmatch(r'obs-live-worker-profiles-[a-z0-9-]{1,20}',value)
            for value in sessions.values()):
        raise ValueError('invalid host predecessor map')
    hosts = {}
    for host in HOSTS:
        selected = sessions[host]
        before = root/f'{previous}-{host}.json'
        after = root/f'{stage}-{host}.json'
        activation = root/f'{selected}-{host}.json'
        prior, target, last = (json.loads(p.read_bytes()) for p in (before,after,activation))
        if (last['session_id']!=selected or last['host']!=host or last['release_id']!=prior['release_id']
                or not last['all_hosts_activated'] or last['activation']['rc']!=0):
            raise ValueError('previous activation disagrees with selected release')
        verify_delta(prior,target,host)
        hosts[host] = dict(release_id=target['release_id'], manifest_sha256=pin(after),
                           previous_release=prior['release_id'], previous_manifest_sha256=pin(before),
                           filesystem_scope=target['capture_profile']['filesystem_capture_cgroup'])
        if per_host:
            hosts[host].update(previous_session=selected, previous_activation_sha256=pin(activation))
    return dict(schema='ambit.fixed-b-observer/v1',stage=stage,build=BUILD,artifacts=CANDIDATE,hosts=hosts,
                comparison='ambit-worker-profiles-noaa-rf002',comparison_job='14880',
                comparison_sha256=pin(root/'ambit-worker-profiles-noaa-rf002'/'qualification-v03.json'),
                acceptance=dict(ranks=8,science='pass',probe_connects_per_rank=1,science_connects_per_rank=0,
                                login_dates=['2023-05-03','2023-05-07'],staged_ranks=[2,6],project_ranks=[0,1,3,4,5,7],
                                provider_requests=0,jobs=1,wire_bytes=352,ring_bytes=4194304,
                                pathname_context=False,require_complete_joint_coverage=True))


def check_assignment(root: Path, bundle: dict) -> str:
    stage = bundle['stage']
    if 'observer_target' not in bundle:
        if stage != HISTORICAL:
            raise ValueError('unbound target stage')
        return stage
    previous = bundle.get('previous_sessions',bundle.get('previous_session'))
    if previous is None:
        raise ValueError('candidate has no predecessor binding')
    if isinstance(previous,dict) and previous.get(HOSTS[0])!=bundle['previous_session']:
        raise ValueError('login predecessor disagrees with the host map')
    if (bundle.get('schema') == 'ambit.hermes-qualification-input/v0.3'
            and bundle.get('purpose') == 'campaign' and bundle.get('profile') in ('A','B','C','D')
            and bundle.get('cases') == ['agent'] and isinstance(previous,dict)
            and re.fullmatch(r'[0-9a-f]{64}',bundle.get('campaign_plan_sha256',''))):
        target = bundle['observer_target']
        filename = bundle.get('campaign_plan_file','')
        if not re.fullmatch(r'noaa-hermes-v03-campaign-block-[0-9]{3}[.]json',filename):
            raise ValueError('invalid prospective campaign plan name')
        plan_path = root/filename
        plan = json.loads(plan_path.read_bytes())
        if (pin(plan_path)!=bundle['campaign_plan_sha256'] or plan['design']!=bundle['design'] or
                dict(run_id=bundle['run_id'],profile=bundle['profile']) not in plan['assignments']):
            raise ValueError('prospective plan does not bind this assignment')
        if campaign_binding(root,stage,bundle['previous_stage'],previous,target.get('control',{}).get('run',''))!=target:
            raise ValueError('campaign instrument or control receipt changed')
        return stage
    if (bundle.get('schema') != 'ambit.hermes-qualification-input/v0.3' or bundle.get('purpose')!='feasible'
            or bundle.get('profile')!='B' or bundle.get('cases')!=['login-fetch'] or stage==HISTORICAL):
        raise ValueError('candidate is scoped to one fixed B qualification')
    if binding(root,stage,bundle['previous_stage'],previous)!=bundle['observer_target']:
        raise ValueError('frozen instrument target or manifests changed')
    return stage


def campaign_binding(root: Path, stage: str, previous: str, sessions: dict[str,str], control: str) -> dict:
    if not re.fullmatch(r'ambit-worker-profiles-noaa-rf[0-9]{3}',control):
        raise ValueError('invalid native control reference')
    expected = binding(root,stage,previous,sessions)
    original_path = root/control/'bundle.json'
    proof_path = root/control/'verification-001'/'strict-b.json'
    original = json.loads(original_path.read_bytes())
    proof = json.loads(proof_path.read_bytes())
    anchor = original['observer_target']
    same_hosts = all(all(anchor['hosts'][h][key]==v[key] for key in ('release_id','manifest_sha256','filesystem_scope'))
                     for h,v in expected['hosts'].items())
    jobs = proof.get('accepted_jobs',[])
    if (proof.get('verdict')!='qualified' or proof.get('run_id')!=control or proof.get('bundle_sha256')!=pin(original_path)
            or proof.get('instrumentation')!=anchor or original.get('stage')!=stage or anchor.get('artifacts')!=CANDIDATE
            or not same_hosts or len(jobs)!=1 or not all(proof.get('checks',{}).get(k) is True for k in
                                                        ('restore','independent_recount'))):
        raise ValueError('the native control does not qualify these candidate releases')
    return dict(schema='ambit.noaa-campaign-observer/v1',stage=stage,build=expected['build'],artifacts=CANDIDATE,
                hosts=expected['hosts'],control=dict(run=control,job=jobs[0],sha256=pin(proof_path)))


def complete_phase(measurement: dict, job: str) -> bool:
    expected = [(job,n) for n in range(8)]
    return (sorted(map(tuple,measurement['covered_ranks']))==expected and measurement['unavailable_ranks']==[]
            and measurement['unresolved_allocation'] is False and measurement['whole_trial'] is not None
            and measurement['whole_trial']==measurement['observed'])


def classification(complete: bool, agreement: bool) -> str:
    if not complete:
        return 'incomplete measurement'
    return 'qualified' if agreement else 'observed discrepancy with complete coverage'


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('bundle',type=Path)
    args=parser.parse_args()
    print(check_assignment(args.bundle.parent.parent,json.loads(args.bundle.read_bytes())))
