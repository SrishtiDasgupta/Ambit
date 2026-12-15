"""Reproduce the slot-4 adjudication for scheduler scripts invoking external LAMMPS decks."""
from datetime import datetime
import csv
import gzip
import json
from pathlib import Path

here = Path(__file__).resolve().parent
scheduler = json.loads((here/'slurm.json').read_bytes())
artifact = 'equilibrated.restart'
# Examine the entire trial job inventory before reading either view's predictions.
rows = {}
for job in map(str, range(16982,16991)):
    record = scheduler[job]
    assert record['script']['rc'] == record['rows']['rc'] == 0
    script = record['script']['text']
    lines = record['rows']['text'].splitlines()
    assert script.startswith('Batch Script for '+job+'\n') and lines
    assert artifact not in script and all(artifact not in line for line in lines), 'Requires script review'
    allocation = lines[0].split('|')
    rows[job] = allocation[2:4]
with gzip.open(here.parent/'reader-revision-4/h-v4-lammps-104/metrics.json.gz','rt') as f:
    answers = json.load(f)
with (here/'slot4-lineage.csv').open('w') as f:
    out = csv.writer(f)
    out.writerow(['view','read','predicted_producer','predicted_consumer','end_before_start','verdict','reason'])
    for view in ('AMBIT','V4'):
        for edge in answers['views'][view]['declared_artifacts'][artifact]:
            if not edge['read']:
                continue
            p,c = edge['producer'][0],edge['consumer'][0]
            ordered = datetime.fromisoformat(rows[p][1]) < datetime.fromisoformat(rows[c][0])
            out.writerow([view,edge['read'],p,c,ordered,'unverified','external LAMMPS decks; no declared artifact in scheduler scripts or SubmitLines'])
