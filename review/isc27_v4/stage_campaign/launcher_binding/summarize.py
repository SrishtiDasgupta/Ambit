"""Reconcile receiver and Slurm identifiers and summarize short timing controls."""
import hashlib
import json
from pathlib import Path
from statistics import median
from src.ambit.isc_launcher_binding import scheduler_creator

base = Path(__file__).resolve().parent
result = []
for packet in sorted(base.glob('receipt0*.jsonl')):
    for line in packet.read_text().splitlines():
        row=json.loads(line)
        kind=row.get('kind')
        if kind not in ('step', 'allocation'):
            result.append(dict(status=row['status'], reason=row.get('reason')))
            continue
        observed=scheduler_creator(row, kind, row['uid'])
        expected=(row['host'], row['pid' if kind=='step' else 'sid'])
        result.append(dict(source=packet.name,job=row['job'],kind=kind,pid=row['pid'],session=row['sid'],
                           scheduler=observed,match=expected==observed))
samples={}
for line in (base/'receipt02.log').read_text().splitlines():
    if 'wall_ns' in line and line.strip().startswith('"'):
        item=json.loads(json.loads(line.strip().rstrip(',')))
        samples.setdefault(item['launcher'],{}).setdefault(str(item['enabled']),[]).append(item['wall_ns']/1e6)
timing={launcher:{state:dict(samples_ms=data,median_ms=median(data)) for state,data in conditions.items()}
        for launcher,conditions in samples.items()}
print(json.dumps(dict(receipts=result,timing=timing),indent=2))
