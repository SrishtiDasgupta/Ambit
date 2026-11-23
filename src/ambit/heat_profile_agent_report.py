"""Verify block custody, replay native heat operations, and summarize all scheduled trials."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from math import isclose
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory

from .cavity_qualification_replay import _host
from .heat_profile_agent import blocks
from .heat_profile_replay import CHANNELS, EXCLUDED
from .heat_qualification import verify
from .worker_profile_replay import HOSTS


def read(path: Path) -> dict:
    return json.loads(path.read_bytes())


def pin(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def save(path: Path, payload: dict) -> None:
    with path.open('x') as stream:
        json.dump(payload, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write('\n')


def start(root: Path, plan: dict) -> dict:
    if plan['blocks'] != blocks() or plan['initial_artifacts'] or (root / 'start-receipt.json').exists():
        raise ValueError('campaign plan or initial state disagrees')
    for files, base in ((plan['launcher_pins'], Path('deploy/ansible')), (plan['source_pins'], root),
                        (plan['analysis_pins'], Path('.'))):
        if any(pin(base / name) != expected for name, expected in files.items()):
            raise ValueError('pinned experiment code changed')
    return dict(plan_sha256=pin(root / 'plan.json'), blocks=plan['blocks'])


def archive_checks(root: Path, campaign: Path, receipt: dict, plan: dict) -> dict:
    """Verify the raw artifacts and recheck every archived numerical verdict."""
    path = root / 'scientific-artifacts.tar.gz'
    if pin(path) != receipt['archive']['sha256']:
        raise ValueError('scientific artifact archive changed')
    if pin(Path(__file__).with_name('heat_qualification.py')) != plan['source_pins']['checker.py']:
        raise ValueError('local checker differs from the frozen checker')
    trial_phase = {}
    with tarfile.open(path) as archive:
        inventory = receipt['archive']['files']
        if set(inventory) != {member.name for member in archive.getmembers()}:
            raise ValueError('scientific archive inventory changed')
        for name, expected in inventory.items():
            member = archive.getmember(name)
            if not member.isfile() or sha256(archive.extractfile(member).read()).hexdigest() != expected:
                raise ValueError(f'archived member changed: {name}')
        for trial in receipt['trials']:
            phases, start_ns = [], None
            for name, expected in sorted(trial.get('journal_pins', {}).items()):
                if inventory.get(name) != expected:
                    raise ValueError('trial journal pin differs from the artifact archive')
                event = json.loads(archive.extractfile(name).read())
                if event['kind'] == 'provider-request':
                    start_ns = event['monotonic_ns']
                if start_ns and event['kind'] in ('provider-response', 'provider-transport-failure', 'controller-failed'):
                    phases.append((event['monotonic_ns']-start_ns)/1e9)
                    start_ns = None
            trial_phase[trial['trial']] = dict(model_seconds=sum(phases), recorded_provider_times=phases)
        checked = {}
        for row in receipt['cases']:
            if not row.get('verdict'):
                continue
            prefix = f"{row['trial']}/{row['case']}"
            with TemporaryDirectory() as temporary:
                work = Path(temporary)
                for name in ('solver.json', 'solution.petsc', 'initial.petsc'):
                    (work / name).write_bytes(archive.extractfile(f'{prefix}/work/{name}').read())
                seed_path = None
                if row.get('seed'):
                    role = 'project/seed.petsc' if row['route'] == 'direct' else 'view/job-inputs/seed.petsc'
                    seed_path = work / 'seed.petsc'
                    seed_path.write_bytes(archive.extractfile(f'{prefix}/{role}').read())
                    if pin(seed_path) != row['seed']['sha256']:
                        raise ValueError('archived seed changed')
                check = verify(work, campaign / 'plan.json', row['job_id'], row['grid'], seed_path, 65 if seed_path else None)
                for name, value in check.items():
                    remote = row['verdict'][name]
                    matches = isclose(value, remote, rel_tol=1e-9, abs_tol=1e-13) if isinstance(value, float) else value == remote
                    if not matches:
                        raise ValueError(f"{row['case']}: local and remote heat checks disagree for {name}")
                checked[row['case']] = check
    return dict(checks=checked, trial_times=trial_phase, scientific_archive_sha256=pin(path))


def source_replay(root: Path, cases: list[dict], plan: dict) -> tuple[dict, list[str]]:
    hosts, errors = {}, []
    for host in HOSTS:
        try:
            sealed = read(root / 'sealed-inputs' / f'{host}.json')
            source = sealed['replay']['native_source_audit']
            audit = sealed['audit']
            storage = audit['capture_terminal']['storage']
            live = json.loads(read(root / f'observer-check-{host}.json')['stdout'])
            complete = (audit['release_id'] == plan['observer_release_ids'][host]
                        and source.get('source_selection') == plan['source_selection']
                        and set(source.get('enabled_sources', ())) == CHANNELS
                        and set(source.get('disabled_sources', ())) == EXCLUDED
                        and set(live['collectors']) == CHANNELS and live.get('excluded_network_collectors_live') is False
                        and sealed['replay']['original_capture_lifecycle_complete'] and source['all_sources_clean']
                        and storage['archive_publication_complete_for_closed_streams']
                        and set(storage['archive_terminal_receipts']) == CHANNELS and not storage['errors']
                        and audit['notices_terminal']['raw_journal_finalized'] is True)
            hosts[host] = _host(root, host, cases, 'sealed-inputs', include_worker_probes=True)
            hosts[host].update(closed_and_clean=complete, notices=audit['notices_terminal'],
                               archive_terminals=storage['archive_terminal_receipts'], actual_collectors=live['collectors'])
            if not complete:
                errors.append(f'{host}: collector selection, source health, or archive closure failed')
        except (OSError, KeyError, ValueError) as error:
            hosts[host] = dict(closed_and_clean=False, error=str(error))
            errors.append(f'{host}: {error}')
    return hosts, errors


def attribute(row: dict, operations: list[tuple[str, dict]]) -> dict:
    ranks = [rank for _, observed in operations for rank in observed['scientific_ranks']]
    login = next((observed for host, observed in operations if host == 'white-lion-login'), None)
    resolved = [rank for rank in ranks if 'unresolved' not in rank]
    step = next((step for step in row.get('accounting', []) if step['JobIDRaw'] == f"{row['job_id']}.0"), None)
    expected = 8 if step and step['NTasks'] == '8' else None
    seed_path = {'direct': '/shared-project/seed.petsc', 'staged': '/job-inputs/seed.petsc'}.get(row['route'])
    objects = row['input_objects']
    backing = objects.get('project' if row['route'] == 'direct' else 'staged')
    opens = [op for rank in resolved for op in rank.get('seed_opens', ())]
    bytes_copied = (row.get('preparation') or {}).get('bytes')
    complete = (expected == 8 and sorted(rank['rank'] for rank in resolved) == list(range(8))
                and row.get('mounts_verified') and len(opens) == (8 if seed_path else 0)
                and all(backing and op['inode'] == backing['inode'] and op['path'] == seed_path
                        and op['verified_mount'] and not op['write'] for op in opens)
                and all(len(rank['seed_opens']) == bool(seed_path) for rank in resolved))
    login_ok = bool(login and login.get('preparation_process') and len(login['submissions']) == 1)
    if login_ok and row['route'] == 'staged':
        login_ok = (backing and objects.get('project') and bytes_copied == 33808 and
                    len(login['preparation_opens']) == 2 and
                    {(op['path'], op['inode'], op['write']) for op in login['preparation_opens']} == {
                        (objects['project']['path'], objects['project']['inode'], False),
                        (backing['path'], backing['inode'], True)})
    elif login_ok:
        login_ok = bytes_copied == 0 and not login['preparation_opens']
    return dict(expected_ranks=expected, resolved_ranks=len(resolved), seed_opens=len(opens), seed_path=seed_path,
                logical_copy_bytes=bytes_copied, rank_links=ranks, login=login, accepted_step=step,
                complete=bool(complete and login_ok))


def block(root: Path, campaign: Path, plan: dict) -> dict:
    [assignment] = [item for item in plan['blocks'] if item['label'] == root.name]
    command = read(root / 'fixed-execution.json') if (root / 'fixed-execution.json').exists() else {}
    if command.get('rc') != 0:
        return dict(assignment=assignment, errors=['block execution did not produce a complete receipt'], trials=[], jobs=[],
                    hosts={}, source_errors=['block execution incomplete'])
    receipt = json.loads(command['stdout'])
    if assignment != receipt['block'] or assignment['order'] != [{k: row[k] for k in ('trial', 'profile')} for row in receipt['trials']]:
        raise ValueError('trial order differs from the frozen assignment')
    evidence = archive_checks(root, campaign, receipt, plan)
    if pin(campaign / 'plan.json') != read(campaign / 'start-receipt.json')['plan_sha256']:
        raise ValueError('campaign plan changed since start')
    cases = [row for row in receipt['cases'] if row.get('scientific_argv')]
    hosts, source_errors = source_replay(root, cases, plan)
    jobs = []
    for index, row in enumerate(cases):
        joined = attribute(row, [(host, result['cases'][index]) for host, result in hosts.items() if 'cases' in result])
        jobs.append(dict(row=row, attribution=joined, independent_replay=evidence['checks'].get(row['case'])))
    jobs.extend(dict(row=row, attribution=None, independent_replay=None) for row in receipt['cases'] if not row.get('scientific_argv'))
    errors = [receipt['stop']] if receipt['stop'] else []
    return dict(assignment=assignment, receipt_sha256=pin(root/'fixed-execution.json'), jobs=jobs, hosts=hosts,
                trials=receipt['trials'], errors=errors, source_errors=source_errors, **evidence)


def sequence_name(sequence: list[tuple[int, str]]) -> str:
    if sequence == [(129, 'zero')]:
        return 'direct fine cold'
    if sequence == [(65, 'zero'), (129, 'zero')]:
        return 'coarse then fine cold'
    if sequence in ([(65, 'zero'), (129, 'direct')], [(65, 'zero'), (129, 'staged')]):
        return 'coarse then fine warm'
    return 'other' if sequence else 'no accepted job'


def campaign_report(campaign: Path, plan: dict) -> dict:
    rows, details = [], {}
    for assignment in plan['blocks']:
        path = campaign.parent / assignment['label'] / 'block-replay.json'
        result = read(path) if path.exists() else dict(trials=[], jobs=[], hosts={}, source_errors=['block replay unavailable'])
        details[assignment['label']] = dict(path=str(path) if path.exists() else None, source_errors=result['source_errors'],
                                           sealed_hosts=sum(row['closed_and_clean'] for row in result['hosts'].values()))
        by_trial = {row['trial']: row for row in result['trials']}
        for trial in assignment['order']:
            row = by_trial.get(trial['trial'], dict(**trial, outcome=dict(state='not-started')))
            attempts = sorted((job for job in result['jobs'] if job['row']['trial'] == trial['trial']),
                              key=lambda job: int(job['row']['attempt'].split('-')[-1]))
            accepted = [job for job in attempts if job['row']['job_id']]
            sequence = [(job['row']['grid'], job['row']['requested_start']) for job in accepted]
            solvers = [json.loads(job['row']['solver_receipt']) for job in accepted if job['row'].get('solver_receipt')]
            phases = ('assembly_seconds', 'setup_seconds', 'solver_seconds', 'initialization_seconds',
                      'seed_load_seconds', 'interpolation_seconds', 'solution_write_seconds')
            times = {name: sum(solver[name] for solver in solvers) for name in phases}
            times.update({name: sum(job['row'].get('timings', {}).get(name) or 0 for job in attempts)
                          for name in ('preparation_seconds', 'scheduler_wait_seconds', 'step_seconds', 'validation_seconds')})
            times['boundary_projection_seconds'] = sum((job['row'].get('seed_offer') or {}).get('seconds', 0) for job in attempts)
            times['final_check_seconds'] = row['outcome'].get('final_check_seconds')
            seen_failures, retries = set(), 0
            for job in attempts:
                run = job['row']
                intent = run['grid'], run['requested_start'], run.get('selected_seed')
                retries += intent in seen_failures
                if run.get('failure') or not run.get('verdict', {}).get('converged'):
                    seen_failures.add(intent)
            attributions = [job['attribution'] for job in attempts if job['attribution']]
            seed_reads = Counter()
            for job in attributions:
                for rank in job['rank_links']:
                    for op in rank.get('seed_opens', ()):
                        seed_reads[op['path']] += 1
            rows.append(dict(**row, block=assignment['label'], first_grid=sequence[0][0] if sequence else None,
                             sequence=sequence, sequence_name=sequence_name(sequence),
                             accepted_jobs=[job['row']['job_id'] for job in accepted], retries=retries,
                             total_iterations=sum(solver['iterations'] for solver in solvers), solver_receipts=len(solvers),
                             times={**times, **result.get('trial_times', {}).get(trial['trial'], {})},
                             logical_copy_bytes=sum(job['logical_copy_bytes'] or 0 for job in attributions),
                             observed_seed_reads=dict(seed_reads), resolved_ranks=sum(job['resolved_ranks'] for job in attributions),
                             expected_ranks=sum(job['expected_ranks'] or 0 for job in attributions),
                             all_job_links_resolved=all(job['complete'] for job in attributions),
                             sealed_hosts=details[assignment['label']]['sealed_hosts']))
    profiles = {}
    for name in ('A', 'D'):
        selected = [row for row in rows if row['profile'] == name]
        profiles[name] = dict(assigned=len(selected), outcomes=dict(Counter(row['outcome']['state'] for row in selected)),
                              sequences=dict(Counter(row['sequence_name'] for row in selected)),
                              total_calls=sum(row.get('model_calls', 0) for row in selected),
                              refusals=sum(row.get('refusals', 0) for row in selected),
                              accepted_jobs=sum(len(row['accepted_jobs']) for row in selected),
                              logical_copy_bytes=sum(row['logical_copy_bytes'] for row in selected),
                              total_iterations=sum(row['total_iterations'] for row in selected),
                              resolved_ranks=sum(row['resolved_ranks'] for row in selected),
                              expected_ranks=sum(row['expected_ranks'] for row in selected))
    return dict(plan_sha256=pin(campaign/'plan.json'), trials=rows, profiles=profiles, blocks=details)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('start', 'block', 'campaign'))
    parser.add_argument('campaign', type=Path)
    parser.add_argument('block', type=Path, nargs='?')
    args = parser.parse_args()
    plan = read(args.campaign / 'plan.json')
    if args.command == 'start':
        save(args.campaign / 'start-receipt.json', start(args.campaign, plan))
    elif args.command == 'block':
        result = block(args.block, args.campaign, plan)
        save(args.block / 'block-replay.json', result)
        print(json.dumps(dict(block=args.block.name, errors=result['errors'], source_errors=result['source_errors'])))
        if result['errors'] or result['source_errors']:
            raise SystemExit(1)
    else:
        result = campaign_report(args.campaign, plan)
        save(args.campaign / 'campaign-results.json', result)
        print(json.dumps(result['profiles']))


if __name__ == '__main__':
    main()
