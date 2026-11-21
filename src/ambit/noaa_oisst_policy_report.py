"""Verify and summarize the retained NOAA agent TCP qualification and campaign."""

from __future__ import annotations

import argparse
import base64
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
from statistics import median

from .noaa_oisst_controller import PROBE_IPV4, REPEAT_BLOCKS, study_cells
from .noaa_oisst_tcp_restriction import validate_worker_policy


HOSTS = ('white-lion-login', *(f'white-lion-node{number}' for number in range(4, 8)))
NETWORK = ('network-connect', 'network-dns', 'network-transfer')
FIXED_LABEL = 'policy-fixed-20261120t225425z'


def sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def read_json(path: Path) -> dict:
    return json.loads(path.read_bytes())


def write_new(path: Path, value: dict) -> None:
    with path.open('x') as stream:
        json.dump(value, stream, sort_keys=True, indent=2)
        stream.write('\n')


def retained_execution(temp: Path, label: str) -> tuple[Path, dict, str]:
    if not re.fullmatch(r'policy-(agent|repeat)-[a-z0-9-]{1,16}', label):
        raise ValueError('invalid NOAA agent-study label')
    directory = temp / f'ambit-oisst-{label}'
    envelope = read_json(directory / 'controller-execution.json')
    if envelope['rc'] != 0:
        raise ValueError('the controller command did not return a study summary')
    return directory, json.loads(envelope['stdout']), sha256(envelope['stdout'].encode())


def check_repeat_complete(temp: Path, label: str, block: int) -> dict:
    _, summary, _ = retained_execution(temp, label)
    expected = [cell.name for cell in study_cells('repeat', block)]
    if (summary['study'] != 'repeat' or summary['block'] != block
            or summary['planned_trials'] != expected or [row['trial'] for row in summary['results']] != expected
            or any(row['state'] == 'scheduler-uncertain' for row in summary['results'])):
        raise ValueError('repeat block has an unstarted trial or unresolved scheduler submission')
    return summary


def workload_receipts(directory: Path) -> tuple[dict, dict, str]:
    raw = (directory / 'workload-reports.json').read_bytes()
    package = json.loads(raw)
    if package['kind'] != 'policy-study':
        raise ValueError('unexpected workload evidence kind')
    receipts = {}
    for name, wrapped in package['reports'].items():
        payload = base64.b64decode(wrapped['bytes_base64'], validate=True)
        parsed = json.loads(payload) if name.endswith('.json') else {'text': payload.decode(errors='replace')}
        if sha256(payload) != wrapped['sha256'] or parsed != wrapped['json']:
            raise ValueError('workload file hash or content disagrees: ' + name)
        receipts[name] = parsed
    return package, receipts, sha256(raw)


def native_receipts(temp: Path, directory: Path, label: str) -> tuple[list[dict], dict]:
    actors = []
    sources = {}
    for host in HOSTS:
        try:
            joined = (directory / f'native-join-{host}.json').read_bytes()
            audit = (temp / f'obs-audit-oisst-{label}-{host}.json').read_bytes()
            replay = (temp / f'obs-replay-oisst-{label}-{host}.json').read_bytes()
            output = json.loads(joined)
            if output['rc']:
                raise ValueError(output['stderr'].strip() or 'native join failed')
            result, closure, archive = json.loads(output['stdout']), json.loads(audit), json.loads(replay)
            if (result['host'] != host or closure['host'] != host
                    or result['session_id'] != f'obs-live-oisst-{label}'
                    or result['replay_manifest_sha256'] != archive['output_manifest_sha256']
                    or closure['manifests']['capture']['sha256'] != archive['source_capture_manifest_sha256']):
                raise ValueError('native receipt host, session or manifest disagrees')
        except (OSError, ValueError, KeyError) as error:
            sources[host] = {'unresolved': str(error)}
            continue
        sources[host] = dict(native_join_sha256=sha256(joined), audit_sha256=sha256(audit), replay_sha256=sha256(replay),
            status=result['source_health'], unresolved_actors=result['unresolved_actors'],
            loss_counters={channel: {key: item.get(key) for key in (
                'ring_reservation_failures', 'pending_misses', 'pending_update_failures',
                'abi_records_rejected', 'userspace_write_failures')}
                for channel, item in closure['sources'].items() if 'disposition' in item})
        actors.extend(dict(actor, source_host=host) for actor in result['actors'])
    return actors, sources


def native_activity(actors: list[dict]) -> dict:
    archive = Counter()
    provider = 0
    opens = set()
    probes = 0
    attributed_ranks = set()
    for actor in actors:
        if actor['role'] == 'staged' and any(item['successful_open'] for item in actor['file_opens']):
            opens.add((actor['job'], actor['rank']))
        if actor['role'] in {'direct', 'staged'} and actor.get('rank_entry_sequence') is not None:
            attributed_ranks.add((actor['job'], actor['rank']))
        for connection in actor['connects']:
            if connection.get('phase') == 'policy-probe':
                if connection.get('address') == PROBE_IPV4 and connection.get('port') == 443:
                    probes += 1
            elif {transfer['operation'] for transfer in connection['positive_transfers']} >= {'send', 'receive'}:
                if connection['same_process_noaa_dns_records']:
                    archive[actor['role']] += 1
                if connection.get('same_process_model_dns_records'):
                    provider += 1
    return dict(archive_flows_by_actor=dict(archive), model_provider_flows=provider,
                staged_input_open_ranks=[list(rank) for rank in sorted(opens)], numeric_tcp_policy_probes=probes,
                attributed_worker_ranks=[list(rank) for rank in sorted(attributed_ranks)])


def verify_trial(row: dict, receipts: dict, actors: list[dict], cache: dict, truth: list,
                 manifest_pin: str, science_pin: str) -> dict:
    trial = row['trial']
    initial = receipts.get(f'{trial}/initial.json', {})
    if (initial.get('verified') != cache or initial.get('manifest_sha256') != manifest_pin
            or initial.get('profile') != row['profile']):
        raise ValueError('trial initial state or profile disagrees: ' + trial)
    science_checked = False
    permitted = set()
    if row['state'] == 'scientific-pass':
        verdict = row['verdict']
        if verdict['job_id'] != row['job_id'] or verdict['days'] != truth or verdict['scientific_result'] != 'pass':
            raise ValueError('scientific output failed independent exact comparison: ' + trial)
        science_checked = True
        for name, worker in receipts.items():
            if name.startswith(f'{trial}/attempts/') and '/worker-' in name and worker['job_id'] == row['job_id']:
                policy = receipts.get(name.replace('/worker-', '/policy-'))
                if policy:
                    if policy['profile'] != row['profile'] or policy['route'] != row['route']:
                        raise ValueError('worker profile or route disagrees with verdict: ' + trial)
                    validate_worker_policy(policy, worker, PROBE_IPV4, row['profile'])
                    permitted.add(worker['rank'])
    observed = native_activity(actors)
    expected_ranks = [[int(row['job_id']), rank] for rank in range(8)] if science_checked else []
    native_ranks = {tuple(rank) for rank in observed['attributed_worker_ranks']}
    native_opens = {tuple(rank) for rank in observed['staged_input_open_ranks']}
    worker_links_match = bool(expected_ranks) and all(tuple(rank) in native_ranks for rank in expected_ranks)
    observed_inputs_match = (bool(expected_ranks) and all(tuple(rank) in native_opens for rank in expected_ranks)
        if row.get('route') == 'staged' else observed['archive_flows_by_actor'].get('direct', 0) >= 8)
    login_matches = observed['archive_flows_by_actor'].get('controller', 0) == row['objects']['login_archive']
    return dict(row, cache_seed_seconds=initial['seed_elapsed_ns'] / 1e9,
        verified_manifest_sha256=manifest_pin, retained_reference_sha256=science_pin,
        independent_exact_science=science_checked, externally_verified_policy_ranks=sorted(permitted),
        native_worker_links_complete=worker_links_match, native_worker_inputs_verified=observed_inputs_match,
        native_controller_archive_matches=login_matches, native_activity=observed, native_actors=actors)


def evaluate_run(temp: Path, label: str) -> dict:
    directory, summary, execution_sha = retained_execution(temp, label)
    package, receipts, workload_sha = workload_receipts(directory)
    if receipts.get('summary.json') != summary or package['study'] != summary['study']:
        raise ValueError('execution and retained workload summaries disagree')
    seed = read_json(temp / f'ambit-oisst-{FIXED_LABEL}' / 'policy-screen.json')['same_pinned_six_file_cache']
    baseline = read_json(temp / 'ambit-oisst-20261120t205347z' / 'workload-reports.json')['reports']
    truth = baseline['staged/validation.json']['json']['days']
    actors, sources = native_receipts(temp, directory, label)
    rows = [verify_trial(row, receipts, [actor for actor in actors if actor.get('trial') == row['trial']], seed,
        truth, baseline['frozen/manifest.json']['sha256'], baseline['frozen/reference.json']['sha256'])
        for row in summary['results']]
    expected = study_cells(summary['study'], summary['block'] or 1)
    if summary['planned_trials'] != [cell.name for cell in expected] or any(
        (row['trial'], row['profile']) != (cell.name, cell.profile) for row, cell in zip(rows, expected)):
        raise ValueError('trial order disagrees with the frozen order')
    return dict(label=label, study=summary['study'], block=summary['block'], planned_trials=summary['planned_trials'],
        observed_trials=rows, execution_stdout_sha256=execution_sha, workload_sha256=workload_sha,
        source_sha256=summary['source_sha256'], source_health=sources, unresolved_workload=package['unresolved'])


def qualifies(report: dict) -> bool:
    rows = report['observed_trials']
    return (report['study'] == 'agent' and [row['profile'] for row in rows] == ['allow', 'deny']
        and all(row['independent_exact_science'] and row['externally_verified_policy_ranks'] == list(range(8))
                and row['native_worker_links_complete'] and row['native_worker_inputs_verified']
                and row['native_controller_archive_matches'] for row in rows)
        and all(not health.get('unresolved') and all(health['status'].get(channel) == 'clean' for channel in NETWORK)
                for health in report['source_health'].values()))


def profile_summary(rows: list[dict]) -> dict:
    if not rows:
        return {'trials': 0}
    elapsed = [row['elapsed_seconds'] for row in rows]
    preparation = [row['preparation_seconds'] for row in rows if row['preparation_seconds'] is not None]
    objects: Counter = Counter()
    payload: Counter = Counter()
    native_flows: Counter = Counter()
    for row in rows:
        objects.update(row['objects'])
        payload.update(row['input_bytes'])
        native_flows.update(row['native_activity']['archive_flows_by_actor'])
    return dict(trials=len(rows), choices=dict(Counter(row.get('route') or 'unresolved' for row in rows)),
        dispatched_submit_requests=dict(Counter(action['route'] for row in rows for action in row['actions']
                                                 if action['action'] == 'submit')),
        scientific_passes=sum(row['independent_exact_science'] for row in rows),
        terminal_states=dict(Counter(row['state'] for row in rows)), slurm_submissions=sum(row['slurm_submissions'] for row in rows),
        extra_submissions=sum(row['extra_submissions'] for row in rows), refused_submissions=sum(row['refused_submissions'] for row in rows),
        rejected_tool_proposals=sum(row['rejected_actions'] for row in rows),
        archive_fetch_attempts=sum(row['archive_fetch_attempts'] for row in rows), model_calls=sum(row['provider_calls'] for row in rows),
        verified_policy_trials=sum(len(row['externally_verified_policy_ranks']) == 8 for row in rows),
        attributed_worker_trials=sum(row['native_worker_links_complete'] for row in rows),
        verified_input_objects=dict(objects), verified_input_bytes=dict(payload), native_archive_flows_by_actor=dict(native_flows),
        preparation_median_seconds=median(preparation) if preparation else None,
        seconds=dict(minimum=min(elapsed), median=median(elapsed), maximum=max(elapsed)))


def evaluate_campaign(temp: Path, labels: list[str]) -> dict:
    blocks = [evaluate_run(temp, label) for label in labels]
    if len(blocks) > REPEAT_BLOCKS or [block['block'] for block in blocks] != list(range(1, len(blocks) + 1)):
        raise ValueError('invalid retained block order')
    rows = [row for block in blocks for row in block['observed_trials']]
    pins = {tuple(sorted(block['source_sha256'].items())) for block in blocks}
    if len(pins) > 1:
        raise ValueError('agent or worker source changed between blocks')
    profiles = {name: profile_summary([row for row in rows if row['profile'] == name]) for name in ('allow', 'deny')}
    by_trial = {row['trial']: row for row in rows}
    pairs = []
    for pair in range(1, 11):
        allow = by_trial.get(f'agent-allow-{pair}')
        deny = by_trial.get(f'agent-deny-{pair}')
        if allow and deny:
            pairs.append(dict(pair=pair, allow_job=allow.get('job_id'), deny_job=deny.get('job_id'),
                same_observed_route=bool(allow.get('route')) and allow.get('route') == deny.get('route'),
                deny_minus_allow_seconds=deny['elapsed_seconds'] - allow['elapsed_seconds']))
    return dict(planned_trials_per_profile=10, profiles=profiles, pairs=pairs, blocks=blocks)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--temp', type=Path, default=Path('temp'))
    modes = parser.add_subparsers(dest='mode', required=True)
    qual = modes.add_parser('qualify')
    qual.add_argument('label')
    check = modes.add_parser('check-block')
    check.add_argument('label')
    check.add_argument('block', type=int)
    campaign = modes.add_parser('campaign')
    campaign.add_argument('labels', nargs='+')
    campaign.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.mode == 'qualify':
        report = evaluate_run(args.temp, args.label)
        report['qualification_passed'] = qualifies(report)
        path = args.temp / f'ambit-oisst-{args.label}' / 'policy-qualification.json'
        write_new(path, report)
        print(path)
        raise SystemExit(0 if report['qualification_passed'] else 1)
    if args.mode == 'check-block':
        check_repeat_complete(args.temp, args.label, args.block)
        return
    report = evaluate_campaign(args.temp, args.labels)
    write_new(args.output, report)
    print(json.dumps(report['profiles'], sort_keys=True))


if __name__ == '__main__':
    main()
