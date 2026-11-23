"""Verify and attribute the fixed heat cases from sealed filesystem-scope captures."""

import argparse
from hashlib import sha256
import json
from math import isclose
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory

from .cavity_qualification_replay import _host
from .heat_qualification import verify
from .worker_profile_replay import HOSTS


CHANNELS = {'process', 'success', 'filesystem'}
EXCLUDED = {'network-connect', 'network-transfer', 'network-dns'}


def _read(path: Path) -> dict:
    return json.loads(path.read_bytes())


def _check_science(plan_path: Path, receipt: dict, archive_path: Path) -> dict:
    info = receipt['archive']
    if sha256(archive_path.read_bytes()).hexdigest() != info['sha256']:
        raise ValueError('heat ordinary artifact archive disagrees with its receipt')
    results = {}
    with tarfile.open(archive_path) as archive:
        if {member.name for member in archive.getmembers()} != set(info['files']):
            raise ValueError('heat ordinary artifact archive inventory disagrees')
        for name, pin in info['files'].items():
            member = archive.getmember(name)
            if not member.isfile() or sha256(archive.extractfile(member).read()).hexdigest() != pin:
                raise ValueError(f'heat ordinary artifact member disagrees: {name}')
        for row in receipt['cases']:
            if not row.get('verdict'):
                continue
            name = row['case']
            role = 'project' if row['route'] == 'direct' else 'staged'
            seed_path = 'project/seed.petsc' if role == 'project' else 'view/job-inputs/seed.petsc'
            seed = archive.extractfile(f'{name}/{seed_path}').read()
            if (sha256(seed).hexdigest(), len(seed)) != (receipt['plan']['seed']['sha256'], 33808):
                raise ValueError(f'archived {role} seed disagrees')
            if receipt['plan']['kind'] == 'control':
                results[name] = row['verdict']
                continue
            with TemporaryDirectory() as tmp:
                work = Path(tmp)
                for file in ('solver.json', 'initial.petsc', 'solution.petsc'):
                    (work / file).write_bytes(archive.extractfile(f'{name}/work/{file}').read())
                field = work / 'seed.petsc'
                field.write_bytes(seed)
                check = verify(work, plan_path, row['job_id'], 129, field, 65)
                for key, value in check.items():
                    saved = row['verdict'][key]
                    if (not isclose(value, saved, rel_tol=1e-9, abs_tol=1e-13) if isinstance(value, float) else value != saved):
                        raise ValueError(f'retained and local heat verdicts disagree for {key}')
                results[name] = check
    return results


def replay(root: Path) -> dict:
    fixed = root / 'fixed-execution.json'
    command = _read(fixed)
    receipt = json.loads(command['stdout'])
    plan = receipt['plan']
    plan_path = root / 'plan.json'
    if command['rc'] or _read(plan_path) != plan or sha256((root / 'checker.py').read_bytes()).hexdigest() != plan['source_pins']['checker.py']:
        raise ValueError('heat plan, result or checker custody disagrees')
    science = _check_science(plan_path, receipt, root / 'scientific-artifacts.tar.gz')
    errors = []
    cases = [dict(case=row['case'], profile=row['profile'], route=row['route'], job_id=row['job_id'],
                  science=science.get(row['case']), logical_copy_bytes=(row.get('preparation') or {}).get('bytes'),
                  operator_validation_seconds=row.get('timings', {}).get('validation_seconds'),
                  total_seconds=row.get('total_seconds'), ranks=[], preparation=None, input_objects=row['input_objects'])
             for row in receipt['cases']]
    if [row['case'] for row in cases] != [row['case'] for row in plan['cases']]:
        errors.append('the frozen set of cases did not complete')
    hosts = {}
    for host in HOSTS:
        sealed = _read(root / 'sealed-inputs' / f'{host}.json')
        source = sealed['replay']['native_source_audit']
        audit = sealed['audit']
        storage = audit['capture_terminal']['storage']
        live = json.loads(_read(root / f'observer-check-{host}.json')['stdout'])
        complete = (source.get('source_selection') == plan['source_selection']
                    and set(source.get('enabled_sources', ())) == CHANNELS and set(source.get('disabled_sources', ())) == EXCLUDED
                    and set(live['collectors']) == CHANNELS and live.get('excluded_network_collectors_live') is False
                    and sealed['replay']['original_capture_lifecycle_complete'] and source['all_sources_clean']
                    and storage['archive_publication_complete_for_closed_streams']
                    and set(storage['archive_terminal_receipts']) == CHANNELS and not storage['errors']
                    and audit['notices_terminal']['raw_journal_finalized'] is True)
        if not complete:
            errors.append(f'{host}: scoped collector readiness, source health, or archive closure failed')
        hosts[host] = _host(root, host, receipt['cases'], 'sealed-inputs', include_worker_probes=True)
        hosts[host].update(coverage=plan['source_selection'], closed_and_clean=complete, actual_collectors=live['collectors'],
                           archive_terminals=storage['archive_terminal_receipts'], notices=audit['notices_terminal'])
        for total, observed in zip(cases, hosts[host]['cases'], strict=True):
            total['ranks'].extend(observed['scientific_ranks'])
            if host.endswith('login'):
                total['preparation'] = observed
    for row, original in zip(cases, receipt['cases'], strict=True):
        name = row['case']
        if not row['science'] or not row['science']['passed'] or not original['mounts_verified']:
            errors.append(f'{name}: independent check or effective worker mount failed')
        preparation = row['preparation']
        opens = preparation['preparation_opens']
        staged = row['route'] == 'staged'
        source = row['input_objects']['staged' if staged else 'project']
        project = row['input_objects']['project']
        if (row['logical_copy_bytes'] != (33808 if staged else 0)
                or not preparation.get('preparation_process') or len(preparation.get('submissions', ())) != 1
                or len(opens) != (2 if staged else 0)
                or (staged and {(op['path'], op['inode'], op['write']) for op in opens} != {
                    (project['path'], project['inode'], False), (source['path'], source['inode'], True)})):
            errors.append(f'{name}: login copy or accepted submission did not resolve')
        seed_path = '/job-inputs/seed.petsc' if staged else '/shared-project/seed.petsc'
        linked = [rank for rank in row['ranks'] if 'unresolved' not in rank]
        row['expected_ranks'] = 8
        row['resolved_ranks'] = len(linked)
        row['seed_source'] = seed_path
        row['accepted_step'] = f"{row['job_id']}.0"
        row['actual_solver_seed_opens'] = sum(len(rank.get('seed_opens', ())) for rank in linked)
        if (sorted(rank['rank'] for rank in linked) != list(range(8))
                or any(len(rank['seed_opens']) != 1 or any(
                    op['path'] != seed_path or not op['verified_mount'] or op['write'] or op['inode'] != source['inode']
                    for op in rank['seed_opens']) for rank in linked)):
            errors.append(f'{name}: scientific/control seed opens did not bind to all expected ranks and backing mounts')
    return dict(passed=not errors, errors=errors, stage=plan['observer_stage'], source_selection=plan['source_selection'],
                kind=plan['kind'], seed_sha256=plan['seed']['sha256'], execution_sha256=sha256(fixed.read_bytes()).hexdigest(),
                cases=cases, hosts=hosts)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    args = parser.parse_args()
    result = replay(args.root)
    name = 'qualification.json' if result['kind'] == 'control' else 'attributed-operations.json'
    with (args.root / name).open('x') as stream:
        json.dump(result, stream, indent=2, sort_keys=True)
        stream.write('\n')
    print(json.dumps(dict(passed=result['passed'], errors=result['errors'], artifact=str(args.root / name))))
    if not result['passed']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
