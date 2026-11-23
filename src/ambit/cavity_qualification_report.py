"""Read retained fixed trials and report the within-block cavity contrasts."""

from __future__ import annotations

import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path


def load_run(path: Path) -> dict:
    raw = (path / 'fixed-execution.json').read_bytes()
    command = json.loads(raw)
    if not command['stdout']:
        return dict(failure=command['stderr'], cases=[], pair=None)
    run = json.loads(command['stdout'])
    validation = path / 'screen-validation-v02.json'
    rechecked = {}
    if validation.exists():
        validation_receipt = json.loads(validation.read_bytes())
        if validation_receipt['fixed_receipt_sha256'] != sha256(raw).hexdigest():
            raise ValueError('corrected validation belongs to a different fixed receipt')
        rechecked = {row['case']: row for row in validation_receipt['cases']}
        run['pair'] = validation_receipt['pair']
    replay_path = path / 'attributed-operations.json'
    captures = defaultdict(list)
    health = {}
    if replay_path.exists():
        replay = json.loads(replay_path.read_bytes())
        if replay['receipt_sha256'] != sha256(raw).hexdigest():
            raise ValueError('native replay is bound to a different fixed receipt')
        for host, source in replay['hosts'].items():
            for case in source['cases']:
                captures[case['case']].append(case)
            health[host] = dict(coverage=source.get('coverage', 'all-native-sources'),
                                filesystem=source['filesystem_terminal'], sources={
                name: item['status'] for name, item in source['source_health'].items()})
    for case in run['cases']:
        if case['case'] in rechecked:
            case['corrected_validation'] = rechecked[case['case']]
        captured = captures[case['case']]
        workers = [rank for host in captured for rank in host['scientific_ranks']]
        case['attribution'] = (dict(ranks=len(workers), linked_ranks=sum('unresolved' not in r for r in workers),
                                   solve_seed_opens=sum(len(rank.get('seed_opens', ())) for rank in workers),
                                   solved_mount_opens=sum(opening['verified_mount'] for rank in workers
                                                          for opening in rank.get('seed_opens', ())),
                                   login_copy_opens=sum(len(host['preparation_opens']) for host in captured))
                               if captured else None)
    return dict(rc=command['rc'], cases=run['cases'], pair=run['pair'], plan=run['plan'], health=health)


def comparisons(matrix: dict) -> list[dict]:
    cases = {row['case']: row for row in matrix['cases']}
    pairs = (('as', 'ad', 'A staged minus A direct'), ('ds', 'as', 'D staged minus A staged'),
             ('ds', 'dc', 'D staged minus D cold'))
    contrasts = []
    for block in range(1, 4):
        for left, right, name in pairs:
            one, two = (cases.get(f'b{block}-{route}') for route in (left, right))
            if not one or not two or not one.get('verdict', {}).get('passed') or not two.get('verdict', {}).get('passed'):
                contrasts.append(dict(block=block, comparison=name, differences=None))
                continue
            x, y = one['verdict']['solver'], two['verdict']['solver']
            differences = {metric: x[metric] - y[metric] for metric in (
                'initialization_seconds', 'solver_seconds', 'nonlinear_iterations', 'linear_iterations')}
            differences['copy_bytes'] = one['preparation']['bytes'] - two['preparation']['bytes']
            differences['whole_attempt_seconds'] = one['total_seconds'] - two['total_seconds']
            for key in ('preparation_seconds', 'step_seconds', 'scheduler_wait_seconds', 'validation_seconds'):
                a, b = one['timings'][key], two['timings'][key]
                differences[key] = a - b if a is not None and b is not None else None
            contrasts.append(dict(block=block, comparison=name, jobs=[one['job_id'], two['job_id']],
                                  differences=differences))
    return contrasts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('screen', type=Path)
    parser.add_argument('--initial-preflight', type=Path)
    parser.add_argument('--restart-check', type=Path)
    parser.add_argument('--matrix', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = dict(screen=load_run(args.screen))
    if args.initial_preflight:
        result['initial_preflight'] = load_run(args.initial_preflight)
    if args.restart_check:
        result['restart_check'] = load_run(args.restart_check)
    if args.matrix:
        matrix = load_run(args.matrix)
        result.update(matrix=matrix, differences=comparisons(matrix))
        if 'plan' in matrix:
            coarse = matrix['plan']['seed']['seconds']
            result['coarse_solution_seconds'] = coarse
            result['complete_workflows'] = [dict(case=row['case'], fine_attempt_seconds=row['total_seconds'],
                                                with_coarse_generation_seconds=coarse + row['total_seconds'])
                                            for row in matrix['cases'] if row.get('verdict', {}).get('passed')]
    with args.output.open('x') as output:
        json.dump(result, output, indent=2, sort_keys=True)


if __name__ == '__main__':
    main()
