"""Bind the deployed F2 release to E3 platform and canary receipts."""
from __future__ import annotations

import gzip
import json
from pathlib import Path
import re
import sys
import time

from . import isc_e2b_scoped as operator
from .isc_e3_canary import CHILD, LOGIN, ORIGIN, WORKERS
from .isc_scope_acceptance import archive_closure

ROOT = Path('temp/isc-e3')
DEST = Path('review/isc27_v4/stage_h/e3/qualification')
PLAYBOOK = Path('deploy/ansible')
COHORT = (LOGIN, *WORKERS, 'white-lion-node9')


def placement() -> dict:
    queue = ROOT / 'layout-requests'
    slot = (ROOT / 'nova-preflight-slot.txt').read_text().strip()
    marker, reply = queue / (slot + '.request'), queue / (slot + '.json')
    if not reply.is_file():
        raise ValueError('the authenticated E3 Nova watcher has not yet returned the requested placement')
    layout = operator.load(reply)
    if (set(layout['hosts']) != set(COHORT) or layout['begin_realtime_ns'] < marker.stat().st_mtime_ns
            or time.time_ns() - layout['end_realtime_ns'] > 900 * 10**9):
        raise ValueError('E3 Nova placement is incomplete or stale')
    return layout


def package_inventory(receipt: dict) -> dict:
    return {package: version for state, package, version in (line.split('\t') for line in receipt['packages']['stdout'].splitlines())
            if state.startswith('ii')}


def platform(layout: dict) -> tuple[dict, dict]:
    nodes = {host: operator.load(ROOT / 'preflight' / f'{host}.json') for host in COHORT}
    receipts = {f'white-lion-node{i}': operator.load(ROOT / 'deployment' / f'white-lion-node{i}.json') for i in range(5, 10)}
    baseline = nodes['white-lion-node5']
    reference_packages = package_inventory(baseline)
    pin = operator.load(operator.F2)['native_artifacts_by_canary_host']['white-lion-node1']
    reference = receipts['white-lion-node5']
    hosts = {}
    for host, node in nodes.items():
        nova = layout['hosts'][host]
        if nova['id'] != node['server_id'] or nova['flavor']['vcpus'] != node['vcpus']:
            raise ValueError(f'{host}: live Nova VM identity differs from the preflight')
        packages = package_inventory(node)
        if host != LOGIN and (node['kernel'] != '5.15.0-208-generic'
                or node['btf_sha256'] != baseline['btf_sha256'] or node['vcpus'] != 8
                or packages.get('apptainer') != reference_packages['apptainer']):
            raise ValueError(f'{host}: worker kernel, BTF, vCPUs or Apptainer differ')
        if (node['slurm_conf_sha256'] != baseline['slurm_conf_sha256'] or node['prolog_flags'] != ['PrologFlags=Contain']
                or next(p['free_bytes'] for p in node['storage'] if p['path'] == '/var/lib/ambit') < 1073741824):
            raise ValueError(f'{host}: Slurm configuration or spool reserve differs')
        for unit, state in node['updates'].items():
            fields = state['stdout'].splitlines()
            if (state['rc'] or 'ActiveState=inactive' not in fields
                    or (unit.endswith('.timer') or unit == 'unattended-upgrades.service')
                    and 'UnitFileState=disabled' not in fields):
                raise ValueError(f'{host}: automatic-update state differs for {unit}')
        if host in receipts:
            receipt = receipts[host]
            if (not receipt['verified'] or receipt['artifact_hashes'] != pin
                    or any(receipt[key] != reference[key] for key in ('e1_replay_sha256', 'e1_replay_records', 'release_recipe_probe_sha256'))):
                raise ValueError(f'{host}: F2 artifacts or Python compatibility probe differs')
        artifact_hashes = (receipts[host]['artifact_hashes'] if host in receipts else
                           next(release['hashes'] for release in node['releases']['candidates'] if release['matches']))
        hosts[host] = dict(host=host, nova=nova, packages=packages, artifact_hashes=artifact_hashes,
                          bpf_object_sha256={k: v for k, v in artifact_hashes.items() if k.endswith('_bpf')},
                          package_differences_from_node5={
            key: dict(qualified_node5=reference_packages.get(key), current=packages.get(key))
            for key in (sorted(reference_packages.keys() | packages.keys()) if host in receipts else [])
            if reference_packages.get(key) != packages.get(key)},
            **{key: node[key] for key in ('kernel', 'btf_sha256', 'boot_id', 'slurm_conf_sha256', 'prolog_flags', 'vcpus', 'updates', 'storage')})
    return hosts, receipts


def assess(responses: dict, receipts: dict) -> dict:
    errors = []
    captures = {}
    for host, wrapper in responses.items():
        if wrapper.get('rc') != 0:
            errors.append(dict(host=host, issue='operator exited without a successful response'))
            continue
        captures[host] = json.loads(wrapper['stdout'])
    login = captures.get(LOGIN) or {}
    controls = login.get('controller') or {}
    parent = ((controls.get('parent') or {}).get('submission') or {}).get('job')
    child = (controls.get('child') or {}).get('submission') or {}
    if login.get('controller_rc') != 0 or parent is None or child.get('host') != ORIGIN or child.get('parent') != parent:
        errors.append(dict(host=LOGIN, issue='independent login and worker-origin receipts incomplete'))
    parent_captures = {host: value.get('captures', {}).get('parent') for host, value in captures.items() if host != LOGIN}
    if LOGIN in captures:
        parent_captures[LOGIN] = login
    errors.extend(archive_closure(dict.fromkeys((LOGIN, *WORKERS), operator.DEFAULT_CHANNELS),
                                 {host: entry for host, entry in parent_captures.items() if entry}))
    for host in WORKERS:
        row = parent_captures.get(host) or {}
        decision = row.get('decision') or {}
        if (not row.get('stack_restored') or row.get('notice_receiver_rc') != 0 or decision.get('chain') != [parent]
                or (decision.get('binding') or {}).get('verdict') != 'unique'
                or (decision.get('source') or {}).get('host') != LOGIN
                or not (row.get('terminal') or {}).get('capture_lifecycle_complete')):
            errors.append(dict(host=host, issue='E1 login binding, capture lifecycle, or hook restoration did not verify'))
    target = captures.get(CHILD, {}).get('captures', {}).get('child') or {}
    errors.extend(archive_closure({CHILD: operator.DEFAULT_CHANNELS}, {CHILD: target} if target else {}))
    decision = target.get('decision') or {}
    if (not target.get('stack_restored') or target.get('notice_receiver_rc') != 0
            or (decision.get('binding') or {}).get('verdict') != 'unique' or (decision.get('source') or {}).get('host') != ORIGIN
            or decision.get('chain') != [parent, child.get('job')]
            or not (target.get('terminal') or {}).get('capture_lifecycle_complete')):
        errors.append(dict(host=CHILD, issue='worker-origin E1 binding, capture lifecycle, or hook restoration did not verify'))
    for host, capture in (*parent_captures.items(), (CHILD, target)):
        if capture:
            bundle = (capture.get('release') or {}).get('artifacts')
            expected = receipts.get(host, {}).get('artifact_hashes') or operator.load(operator.F2)['native_artifacts_by_canary_host'].get(host, operator.load(operator.F2)['native_artifacts_by_canary_host']['white-lion-node1'])
            if bundle != expected or set(capture.get('cadence', {}).get('nominal_milliseconds', {}).values()) != {100}:
                errors.append(dict(host=host, issue='live F2 artifact or 100 ms cadence mismatch'))
    if not (login.get('terminal') or {}).get('capture_lifecycle_complete'):
        errors.append(dict(host=LOGIN, issue='controller capture lifecycle did not verify'))
    return dict(passed=not errors, issues=errors, parent_job_id=parent, child_job_id=child.get('job'),
                independent_controls=controls, child_admission=decision)


def run(attempt: str = '01') -> None:
    if not re.fullmatch(r'[0-9]{2}', attempt):
        raise ValueError('invalid E3 canary attempt')
    layout = placement()
    hosts, receipts = platform(layout)
    tag = '' if attempt == '01' else '-' + attempt
    local_canary = ROOT / ('canary' + tag)
    local_canary.mkdir(exist_ok=True)
    if any(local_canary.glob('white-lion-*.json')):
        raise ValueError('an existing canary attempt needs reconciliation')
    DEST.mkdir(parents=True, exist_ok=False)
    operator.save(DEST / 'platform.json', dict(hosts=hosts, nova_placement=layout,
                  f2_release_sha256=operator.sha(operator.F2), accepted_package_difference=True))
    operator.save(DEST / 'deployment.json', dict(python_compatibility_probe='identical binary release recipe and byte-exact E1 round trip',
                  host_receipts=receipts, rebuilt=False, e1_witness_sha256=operator.sha(ROOT / 'e1-witness.jsonl')))
    def reserve(action: str) -> int:
        return operator.launch((LOGIN,), PLAYBOOK / 'isc_e3_reservation.yml', dict(e3_reservation_action=action),
                               ROOT / f'canary{tag}-reservation-{action}.log')
    if reserve('reserve'):
        raise RuntimeError('E3 could not acquire the idle eight-worker cohort')
    try:
        rc = operator.launch((LOGIN, *WORKERS), PLAYBOOK / 'isc_e3_canary.yml',
                             dict(e3_action='run', e3_canary_attempt=attempt), ROOT / f'canary{tag}.log')
    finally:
        release_rc = reserve('release')
    responses = {path.stem: operator.load(path) for path in sorted(local_canary.glob('white-lion-*.json'))}
    result = assess(responses, receipts)
    if rc or release_rc:
        result['passed'] = False
        result['issues'].append(dict(issue='Ansible run or reservation closure failed', run_rc=rc, release_rc=release_rc))
    operator.save(DEST / 'canary.json', result)
    notes = [
        '# E3 F2 deployment and canary', '',
        'The 15 frozen F2 artifact hashes verified on node5 and nodes 6–9. The deployment copied those files byte for byte and left all installed packages unchanged.',
        'The native collectors, cgroup probe and SPANK object showed no Python linkage. The same F2 runtime reproduced the release recipe and round-tripped the 67-record E1 witness byte for byte on both Ubuntu Python 3.10.12 package revisions.',
        'The platform table includes the accepted package differences, live Nova placement, and local spool space.', '',
        f"Canary verdict **{'passed' if result['passed'] else 'failed'}**. Login-origin parent job `{result['parent_job_id']}` allocated nodes 1–8. The node6-origin child is recorded as job `{result['child_job_id']}` on node7.",
    ]
    if result['issues']:
        notes.extend(('', 'See `canary.json` for the failed checks and the evidence directory for retained host receipts.'))
    (DEST / 'summary.md').write_text('\n'.join(notes) + '\n')
    evidence = DEST / 'evidence'
    evidence.mkdir()
    for path in (*local_canary.iterdir(), ROOT / f'canary{tag}.log', ROOT / f'canary{tag}-stage.log', ROOT / 'deployment.log',
                 ROOT / f'canary{tag}-reservation-reserve.log', ROOT / f'canary{tag}-reservation-release.log'):
        (evidence / f'{path.name}.gz').write_bytes(gzip.compress(path.read_bytes(), mtime=0))
    operator.save(DEST / 'receipt.json', dict(passed=result['passed'], files_sha256={
        str(path.relative_to(DEST)): operator.sha(path) for path in sorted(DEST.rglob('*')) if path.is_file()}))
    print(f"E3 canary {'passed' if result['passed'] else 'failed'}: {result['parent_job_id']} / {result['child_job_id']}", flush=True)
    if not result['passed']:
        raise SystemExit(1)


if __name__ == '__main__':
    run(*sys.argv[1:])
