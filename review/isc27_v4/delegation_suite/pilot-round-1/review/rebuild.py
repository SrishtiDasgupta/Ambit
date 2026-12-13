"""Reproduce the reviewed counts from the published pilot packets."""
import csv
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[4]))
sys.path.insert(0,str(HERE.parents[1]))
from component_report import project_components

resumed = HERE.parent/'resumed'
counts = []
for trial in sorted(p for p in resumed.glob('h-v4-*') if p.is_dir()):
    ledger = list(map(json.loads,gzip.open(trial/'independent-checks.jsonl.gz')))
    jobs = {j['job'] for j in json.loads((trial/'window.json').read_bytes())['jobs']}
    files = {f'scheduler/{p.name}':p.read_text() for p in (trial/'scheduler').glob('*.psv')}
    source = json.loads((HERE/'ownership-source.json').read_bytes()) if trial.name=='h-v4-lammps-51' else {}
    project_components(trial,ledger,jobs,files,source)
    with (trial/'review-counts.csv').open() as stream:
        counts.extend(csv.DictReader(stream))
with (HERE/'round-counts.csv').open('w',newline='') as stream:
    writer = csv.DictWriter(stream,fieldnames=counts[0].keys(),lineterminator='\n')
    writer.writeheader()
    writer.writerows(counts)
