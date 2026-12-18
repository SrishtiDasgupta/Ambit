"""Preflight the whole block against the ten measured million-open NFS pairs."""
import json
from pathlib import Path
import math

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
MIB = 2**20

def read(path):
    rows = {}
    for line in path.read_text().splitlines():
        if '"msg": "{' not in line:
            continue
        r = json.loads(json.loads('{' + line.strip() + '}')['msg'])
        host = r['host']
        if host in ['white-lion-login', *('white-lion-node' + str(i) for i in range(1, 5))]:
            rows[host] = r['observer']
        if host == 'white-lion-login':
            rows['NFS'] = r['shared']
    if len(rows) != 6:
        raise ValueError(f'Incomplete storage sample in {path}')
    return rows

def main():
    files = sorted((HERE.parents[1] / 'results/opens').glob('pair-*/*-source.json'))
    runs = sorted(REPO / json.loads(f.read_text())['directory'] for f in files)
    if len(set(runs)) != 20:
        raise ValueError('Expected 20 distinct reference arms')
    samples = [read(run / 'storage.log') for run in runs]
    current = read(HERE / 'storage.log')
    result = {}
    for host, row in current.items():
        worst = max(max(0, a[host]['available_bytes'] - b[host]['available_bytes'])
                    for a, b in zip(samples, samples[1:]))
        margin = row['available_bytes'] - row['minimum_bytes']
        # Allow 20 times the worst observed interval plus a fixed contingency.
        contingency = (1024 if host == 'NFS' else 64) * MIB
        required = 20 * worst + contingency
        result[host] = dict(worst_interval_bytes=worst, required_above_reserve_bytes=required,
                            actual_above_reserve_bytes=margin, passed=margin >= required)
        print(host, 'MiB above reserve', round(margin/MIB,1), 'required', math.ceil(required/MIB))
    (HERE / 'block-budget.json').write_text(json.dumps(result, indent=2)+'\n')
    if not all(r['passed'] for r in result.values()):
        raise SystemExit('Complete-block budget not met')

if __name__ == '__main__':
    main()
