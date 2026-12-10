"""Run and analyze the preassigned E3a NOAA scaling blocks."""
from __future__ import annotations

import argparse
from collections import defaultdict
from functools import partial
import gzip
import json
from pathlib import Path
import subprocess
import time

from . import isc_e2b_scoped as operator
from .isc_e2b_stats import block_deltas
from .isc_e3_qualify import COHORT, DEST as QUALIFICATION, LOGIN, PLAYBOOK, ROOT, WORKERS

REVIEW = QUALIFICATION.parent
ASSIGNMENTS = REVIEW.parent / 'assignments.json'
DEST = REVIEW / 'e3a_scaling'


def schedule(assigned: list[dict], units: int) -> list[dict]:
    rows = []
    for spec in assigned:
        count, ranks = spec['nodes'], spec['ranks_per_node']
        replication, member = spec['replication'], spec['member']
        rows.append(dict(spec, slot=f'arm-b208-e3a-{replication}-{count}x{ranks}-{member}',
                         e3_nodes=list(WORKERS[:count]), units=units, route='noaa', kind='scaling'))
    groups = defaultdict(list)
    for row in rows:
        groups[row['nodes'], row['ranks_per_node'], row['replication']].append(row)
    if len(rows) != 60 or len(groups) != 15 or len({row['slot'] for row in rows}) != 60:
        raise ValueError('E3a needs the 60 distinct frozen arms')
    for group in groups.values():
        if [row['mode'] for row in group] != ['off', 'default', 'default', 'off']:
            raise ValueError('E3a block differs from the frozen ABBA order')
    return rows


def placement(snapshot: dict, frozen: dict) -> None:
    if set(snapshot['hosts']) != set(COHORT) or any(row['hostId'] != frozen['hosts'][host]['hostId']
            for host, row in snapshot['hosts'].items()):
        raise ValueError('Nova placement differs from the frozen E3a assignment')


def extract(row: dict) -> dict:
    receipt = row['hosts'][LOGIN]['operands']
    ranks = [{key: value[key] for key in ('rank', 'host', 'cpus', 'body_ns', 'scientific_rank')} for value in receipt['ranks']]
    actual = defaultdict(list)
    for rank in ranks:
        actual[rank['host']].append(rank)
    if (len(ranks) != row['total_ranks'] or set(actual) != set(row['e3_nodes']) or
            [item['rank'] for item in ranks] != list(range(row['total_ranks'])) or
            max(r['body_ns'] for r in ranks) != row['ordinary']['science']['body_ns']):
        raise ValueError('distributed NOAA rank identity, allocation or timing differs')
    for host, group in actual.items():
        cores = [core for rank in group for core in rank['cpus']]
        if (len(group) != row['ranks_per_node'] or any(not item['cpus'] for item in group)
                or len(cores) != len(set(cores)) or any(item['rank'] % 8 != item['scientific_rank'] for item in group)):
            raise ValueError(f'{host}: incorrect rank binding or science lane')
    sites = {}
    for host, capture in row['hosts'].items():
        before, after = capture['before'], capture['after']
        span = (after['counters_monotonic_ns'] - before['counters_monotonic_ns']) / 1e9
        if span <= 0 or before['packets'].keys() != after['packets'].keys():
            raise ValueError(f'{host}: invalid packet measurement interval')
        rates = {interface: dict(rx=(after['packets'][interface][0] - value[0]) / span,
                                 tx=(after['packets'][interface][1] - value[1]) / span)
                 for interface, value in before['packets'].items()}
        if any(min(value.values()) < 0 for value in rates.values()):
            raise ValueError(f'{host}: packet counter reset')
        native = row.get('native_evidence', {}).get(host, {})
        cgroup = capture.get('cgroup_first_seen_boottime_ns')
        binding = capture.get('admission_verified_boottime_ns')
        rank_event = native.get('source', {}).get('first_rank_event_boottime_ns')
        if host != LOGIN and row['mode'] == 'default' and not (cgroup and binding and rank_event and cgroup <= binding <= rank_event):
            raise ValueError(f'{host}: missing ordered cgroup, binding or first rank event witness')
        sites[host] = dict(packets_per_second=rates, packet_window_seconds=span,
                           nova_hostId=row['layout_before']['hosts'][host]['hostId'],
                           admission=dict(cgroup_first_seen_boottime_ns=cgroup, binding_boottime_ns=binding,
                                          first_rank_event_boottime_ns=rank_event,
                                          first_seen_to_binding_ns=binding - cgroup if cgroup and binding else None,
                                          first_seen_to_rank_event_ns=rank_event - cgroup if cgroup and rank_event else None),
                           archive_ingest=native.get('archive_ingest'),
                           steal_percent=row['steal_percent'][host])
    return dict(ranks=ranks, hosts=sites)


def statistics_for_blocks(plan: list[dict], records: dict[str, dict]) -> list[dict]:
    grouped = defaultdict(list)
    for row in plan:
        grouped[row['nodes'], row['ranks_per_node'], row['replication']].append(row['slot'])
    blocks = []
    for shape, slots in grouped.items():
        row = dict(nodes=shape[0], ranks_per_node=shape[1], replication=shape[2], slots=slots,
                   incomplete=[slot for slot in slots if slot not in records or records[slot]['diagnostics']])
        blocks.append(row)
        if row['incomplete']:
            continue
        arms = [records[slot] for slot in slots]
        witnesses = [arm['scaling']['ranks'] for arm in arms]
        keys = ('rank', 'scientific_rank', 'host', 'cpus')
        if any([[rank[key] for key in keys] for rank in ranks] !=
               [[rank[key] for key in keys] for rank in witnesses[0]] for ranks in witnesses[1:]):
            row['incomplete'] = ['rank binding changed within the block']
            continue
        row['high_steal'] = any(witness['percent'] > 5 for arm in arms for witness in arm['steal_percent'].values())
        row['slowest_rank'] = block_deltas(tuple(arm['phase_seconds'] for arm in arms))
        row['total'] = block_deltas(tuple(arm['total_seconds'] for arm in arms))
        row['rank'] = {str(first['rank']): block_deltas(tuple(ranks[i]['body_ns'] for ranks in witnesses))
                       for i, first in enumerate(witnesses[0])}
        workers = {item['host'] for item in witnesses[0]}
        groups = defaultdict(set)
        for host in workers:
            groups[arms[0]['scaling']['hosts'][host]['nova_hostId']].add(host)
        row['guest'] = {host: block_deltas(tuple(max(rank['body_ns'] for rank in ranks if rank['host'] == host)
                                             for ranks in witnesses)) for host in sorted(workers)}
        row['nova_host'] = {host_id: dict(guests=sorted(guests), **block_deltas(tuple(
            max(rank['body_ns'] for rank in ranks if rank['host'] in guests) for ranks in witnesses)))
            for host_id, guests in sorted(groups.items())}
    return blocks


def statistics_summary(blocks: list[dict]) -> dict:
    grouped = defaultdict(list)
    for row in blocks:
        shape = f"{row['nodes']}x{row['ranks_per_node']}"
        if row['incomplete']:
            continue
        for key in ('slowest_rank', 'total'):
            grouped[f'{shape}/{key}'].append(row[key]['mean_percent'])
            if not row['high_steal']:
                grouped[f'{shape}/{key}/excluding-blocks-above-5pct-steal'].append(row[key]['mean_percent'])
        for key in ('guest', 'nova_host', 'rank'):
            for role, result in row[key].items():
                grouped[f'{shape}/{key}/{role}'].append(result['mean_percent'])
    result = subprocess.run(['/usr/bin/python3', '-B', '-c',
        'import json,sys; from src.ambit.isc_e2b_stats import inference; '
        'json.dump({k: {field: value for field, value in inference(v).items() '
        'if field not in ("equivalence", "tost_pvalues")} for k,v in json.load(sys.stdin).items()},sys.stdout)'],
        input=json.dumps(grouped), text=True, capture_output=True, check=True)
    return json.loads(result.stdout)


def retained_arms(plan: list[dict], destination: Path) -> dict[str, dict]:
    records = {}
    unstarted = False
    expected_names = {f"{spec['slot']}.json.gz" for spec in plan}
    if {path.name for path in destination.glob("*.json.gz")} - expected_names:
        raise ValueError("unexpected retained E3a arm")
    for spec in plan:
        slot = spec['slot']
        path = destination / f"{slot}.json.gz"
        if not path.is_file():
            if (ROOT / 'arms' / slot).exists():
                raise ValueError(f"{slot} has a retained attempt requiring reconciliation")
            unstarted = True
            continue
        record = json.loads(gzip.decompress(path.read_bytes()))
        if unstarted or any(record.get(field) != spec[field] for field in ('slot', 'mode', 'route', 'e3_nodes')):
            raise ValueError(f"{slot} differs from the frozen E3a schedule")
        records[slot] = record
    return records


def run(*, resume: bool = False) -> None:
    gate = operator.load(QUALIFICATION / 'receipt.json')
    if not gate['passed'] or any(operator.sha(QUALIFICATION / name) != checksum for name, checksum in gate['files_sha256'].items()):
        raise ValueError('eight-node E3 qualification and exact custody are required')
    fixture = operator.load(ROOT / 'scaling-fixture.json')
    witness = operator.load(ROOT / 'fixture-observed.json')
    if (not witness['science']['passed'] or witness['hosts'] != ['white-lion-node9']
            or len(witness['ranks']) != 8 or witness['units'] != fixture['units']):
        raise ValueError('the off-cohort scaling fixture did not verify')
    if not 60 <= witness['science']['body_ns'] / 1e9 <= 120:
        raise ValueError('the off-cohort scaling pilot is too far from the 90-second target; review before freezing')
    plan = schedule(operator.load(ASSIGNMENTS)['e3_scaling'], fixture['units'])
    snapshot = operator.prior.live_layout(f'probe-{time.time_ns()}', ROOT, expected_hosts=COHORT)
    initial = operator.load(QUALIFICATION / 'platform.json')['hosts']
    hosts = {host: dict(platform, hostId=platform['nova']['hostId']) for host, platform in initial.items()}
    fingerprint = DEST / 'platform-fingerprint.json'
    if not resume:
        DEST.mkdir()
        operator.save(fingerprint, dict(hosts=hosts, live_placement=snapshot, release_sha256=operator.sha(operator.F2)))
    elif operator.load(fingerprint)['release_sha256'] != operator.sha(operator.F2):
        raise ValueError('the F2 release changed since E3a started')
    check = partial(placement, frozen=operator.load(fingerprint))
    check(snapshot)
    freeze = dict(rows=plan, fixture=fixture, qualification_sha256=operator.sha(QUALIFICATION / 'receipt.json'),
                  platform_fingerprint_sha256=operator.sha(fingerprint), assignments_sha256=operator.sha(ASSIGNMENTS))
    if resume:
        if operator.load(DEST / 'frozen.json') != freeze or operator.load(DEST / 'fixture-qualification.json') != witness:
            raise ValueError('the frozen E3a plan or qualification changed')
        records = retained_arms(plan, DEST / 'runs')
        print(f"Resuming E3a with {len(records)} retained arms of {len(plan)}", flush=True)
    else:
        operator.save(DEST / 'frozen.json', freeze)
        operator.save(DEST / 'fixture-qualification.json', witness)
        (DEST / 'runs').mkdir()
        records = {}
    suffix = f'-resume-{time.time_ns()}' if resume else ''
    def launch(play: str, selected: tuple[str, ...], args: dict, log: str) -> None:
        path = ROOT / (log + suffix)
        if operator.launch(selected, PLAYBOOK / play, args, path):
            raise RuntimeError(f'E3a gate failed, see {path}')
    if not resume:
        launch('isc_e2b_scoped.yml', (LOGIN, *WORKERS), dict(action='stage', e3_experiment=True,
               stage='/var/tmp/isc-e3-scaling-tools-v01'), 'scaling-stage.log')
    launch('isc_e3_reservation.yml', (LOGIN,), dict(e3_reservation_action='reserve'), 'scaling-reserve.log')
    try:
        for spec in plan:
            if spec['slot'] in records:
                continue
            row = operator.arm(spec, fingerprint, placement_check=check)
            if not row['diagnostics']:
                try:
                    row['scaling'] = extract(row)
                except (KeyError, ValueError) as error:
                    row['diagnostics'].append(dict(issue=str(error)))
            records[row['slot']] = row
            raw = (json.dumps(row, sort_keys=True, allow_nan=False) + '\n').encode()
            (DEST / 'runs' / f"{row['slot']}.json.gz").write_bytes(gzip.compress(raw, mtime=0))
            if set(row['hosts']) != {LOGIN, *spec['e3_nodes']} or not row.get('layout_after'):
                raise RuntimeError('reconcile E3a host delivery or placement before advancing')
            check(row['layout_after'])
    finally:
        try:
            launch('isc_e3_reservation.yml', (LOGIN,), dict(e3_reservation_action='release'), 'scaling-release.log')
        finally:
            blocks = statistics_for_blocks(plan, records)
            estimates = statistics_summary(blocks)
            operator.save(DEST / 'results.json', dict(blocks=blocks, inference=estimates))
            lines = ['# E3a NOAA weak scaling', '',
                     '| Nodes × ranks per node | Blocks | Slowest-rank slowdown (%) | 95% CI | One-sided 95% upper (%) |',
                     '| --- | ---: | ---: | --- | ---: |']
            for nodes, ranks in sorted({(row['nodes'], row['ranks_per_node']) for row in plan}):
                key = f'{nodes}x{ranks}/slowest_rank'
                result = estimates.get(key, {})
                interval = result.get('two_sided_ci95_percent')
                pretty = lambda value: f'{value:.2f}' if value is not None else 'Unavailable'
                ci = f'[{interval[0]:.2f}, {interval[1]:.2f}]' if interval else 'Unavailable'
                lines.append(f"| {nodes} × {ranks} | {result.get('n', 0)} | {pretty(result.get('estimate_percent'))} | {ci} | {pretty(result.get('upper95_percent'))} |")
            lines += ['', 'The results include paired deltas by Slurm rank, VM, and physical Nova host. Physical-host timings use the slowest rank across the guests on that host. Placement effects are descriptive.',
                      'Admission timing starts at the worker’s first observation of the job cgroup. Archive ingest spans the first published segment commit through terminal publication. The per-arm records retain the underlying timestamps.']
            (DEST / 'summary.md').write_text('\n'.join(lines) + '\n')
            operator.save(DEST / 'receipt.json', dict(assigned=len(plan), attempted=len(records),
                          passed=sum(not row['diagnostics'] for row in records.values()), files_sha256={
                          str(path.relative_to(DEST)): operator.sha(path) for path in sorted(DEST.rglob('*'))
                          if path.is_file() and path != DEST / 'receipt.json'}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--resume', action='store_true')
    run(resume=parser.parse_args().resume)
