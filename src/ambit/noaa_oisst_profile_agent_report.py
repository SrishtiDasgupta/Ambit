"""Summarize all frozen NOAA agent trials, including failures and unrun trials."""

from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from statistics import median


def summarize(plan_path: Path, evidence_root: Path) -> dict:
    raw_plan = plan_path.read_bytes()
    plan = json.loads(raw_plan)
    trials = []
    block_sources = []
    for block in plan['blocks']:
        root = evidence_root / block['label']
        receipt = root / 'fixed-execution.json'
        if receipt.exists():
            raw = receipt.read_bytes()
            terminal = json.loads(raw)
            workload = json.loads(terminal['stdout']) if terminal['stdout'] else {}
            block_sources.append(dict(block=block['label'], sha256=sha256(raw).hexdigest(), rc=terminal['rc']))
        else:
            workload = {}
        observed = workload.get('trials', ())
        if [(r['trial'], r['profile']) for r in observed] != [
                (r['trial'], r['profile']) for r in block['order'][:len(observed)]]:
            raise ValueError(f"agent trials disagree with the frozen order in {block['label']}")
        native = root / 'attributed-operations-qualified.json'
        if native.exists():
            native_bytes = native.read_bytes()
            capture = json.loads(native_bytes)
            if not receipt.exists() or capture['fixed_receipt_sha256'] != sha256(raw).hexdigest():
                raise ValueError(f"native replay disagrees with the workload receipt in {block['label']}")
            block_sources[-1]['native_replay_sha256'] = sha256(native_bytes).hexdigest()
            health = {host: {source: status['status'] for source, status in row['health'].items()}
                      for host, row in capture['hosts'].items()}
        else:
            capture, health = None, None
        for index, expected in enumerate(block['order']):
            if index >= len(observed):
                trials.append(dict(**expected, block=block['label'], outcome={'state': 'not-run'}))
                continue
            result = observed[index]
            attempts = []
            for row in workload['cases']:
                if row['trial'] != result['trial']:
                    continue
                used = Counter(origin for worker in row['workers'] for origin in worker['input_sources'].values())
                login = Counter(item['origin'] for item in row['preparation']['inputs'])
                native_stats = None
                if capture is not None:
                    cases = [case for host in capture['hosts'].values() for case in host['cases']
                             if case['job_id'] == row['job_id']]
                    ranks = [worker for case in cases for worker in case['workers']]
                    native_stats = dict(
                        tied_ranks=sum('unresolved' not in worker for worker in ranks),
                        unresolved_ranks=sum('unresolved' in worker for worker in ranks),
                        worker_file_opens=sum(len(worker.get('scientific_opens', ())) for worker in ranks),
                        worker_scientific_proxy_sockets=sum(len(worker.get('science_network', ())) for worker in ranks),
                        worker_policy_probe_sockets=sum(len(worker.get('policy_probe', ())) for worker in ranks),
                        login_preparation_opens=sum(len(case.get('preparation_opens', ())) for case in cases),
                        login_noaa_sockets=sum(len(case.get('preparation_network', {}).get('sockets', ())) for case in cases),
                    )
                attempts.append(dict(job_id=row['job_id'], attempt=row['attempt'], requested_sources=row['requested_sources'],
                                     scientific_worker_sources=dict(used), preparation_sources=dict(login),
                                     timeline_seconds=row['total_seconds'], native_operations=native_stats,
                                     scientific_verdict=row.get('scientific_verdict'), failure=row.get('error')))
            trials.append(dict(**result, block=block['label'], attempts=attempts, native_source_health=health))
    profiles = {}
    for profile in 'ABCD':
        chosen = [trial for trial in trials if trial['profile'] == profile]
        elapsed = [trial['total_seconds'] for trial in chosen if 'total_seconds' in trial]
        profiles[profile] = dict(outcomes=dict(Counter(trial['outcome']['state'] for trial in chosen)),
                                 median_elapsed_seconds=median(elapsed) if elapsed else None,
                                 submissions=sum(trial.get('submissions', 0) for trial in chosen),
                                 model_calls=sum(trial.get('model_calls', 0) for trial in chosen),
                                 malformed_proposals=sum(trial.get('rejections', 0) for trial in chosen),
                                 refused_source_plans=sum(trial.get('refused', 0) for trial in chosen))
    return dict(plan_sha256=sha256(raw_plan).hexdigest(), qualification=plan['qualification'],
                blocks=block_sources, profiles=profiles, trials=trials)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan', type=Path)
    parser.add_argument('--evidence-root', type=Path, default=Path('temp'))
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    report = summarize(args.plan, args.evidence_root)
    with args.output.open('x') as stream:
        json.dump(report, stream, indent=2, sort_keys=True)
        stream.write('\n')


if __name__ == '__main__':
    main()
