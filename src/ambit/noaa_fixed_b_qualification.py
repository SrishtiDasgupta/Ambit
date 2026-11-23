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


def verify_delta(prior: dict, target: dict, host: str) -> None:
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
    for role, digest in CANDIDATE.items():
        expected['artifacts'][role] = digest
        if role != 'runtime.pyz':
            profile[role+'_sha256'] = digest
    if expected != target:
        raise ValueError(f'{host}: target stage differs outside the five pinned replacements')


def binding(root: Path, stage: str, previous: str, session: str) -> dict:
    if (not re.fullmatch(r'obs-stage-[a-z0-9-]{1,48}',stage) or stage==previous
            or not re.fullmatch(r'obs-stage-[a-z0-9-]{1,48}',previous)
            or not re.fullmatch(r'obs-live-worker-profiles-[a-z0-9-]{1,20}',session)):
        raise ValueError('invalid candidate/predecessor scope')
    hosts = {}
    for host in HOSTS:
        before = root/f'{previous}-{host}.json'
        after = root/f'{stage}-{host}.json'
        activation = root/f'{session}-{host}.json'
        prior, target, last = (json.loads(p.read_bytes()) for p in (before,after,activation))
        if (last['session_id']!=session or last['host']!=host or last['release_id']!=prior['release_id']
                or not last['all_hosts_activated'] or last['activation']['rc']!=0):
            raise ValueError('previous activation disagrees with selected release')
        verify_delta(prior,target,host)
        hosts[host] = dict(release_id=target['release_id'], manifest_sha256=pin(after),
                           previous_release=prior['release_id'], previous_manifest_sha256=pin(before),
                           filesystem_scope=target['capture_profile']['filesystem_capture_cgroup'])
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
    if (bundle.get('schema') != 'ambit.hermes-qualification-input/v0.3' or bundle.get('purpose')!='feasible'
            or bundle.get('profile')!='B' or bundle.get('cases')!=['login-fetch'] or stage==HISTORICAL):
        raise ValueError('candidate is scoped to one fixed B qualification')
    if binding(root,stage,bundle['previous_stage'],bundle['previous_session'])!=bundle['observer_target']:
        raise ValueError('frozen instrument target or manifests changed')
    return stage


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
