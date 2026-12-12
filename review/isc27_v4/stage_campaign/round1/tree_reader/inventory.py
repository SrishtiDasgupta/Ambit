"""Reconcile later worker identities to pretrial fixture hashes."""
import json
from pathlib import Path

root=Path(__file__).resolve().parent
rows=[]
for line in (root/'identity.log').read_text().splitlines():
    if '"objects.stdout":' in line:
        rows.extend(json.loads(json.loads('{'+line.strip()+'}')['objects.stdout']))
assert len(rows)==6
for slot in ('h-v4-noaa-01','h-v4-lammps-01','h-v4-gr4j-01'):
    base=root.parent/'storage'/slot
    fixture=json.loads((base/'fixture.json').read_bytes())
    selected=[]
    for row in rows:
        if row['slot']!=slot:
            continue
        if row['path'].startswith('/var/lib/'):
            index=int(row['host'].removeprefix('white-lion-node'))-1
            expected=json.loads((root/'source/gr4j-pretrial-site.json').read_bytes())['forcing'][index]
        else:
            expected=fixture['inputs'][Path(row['path']).name]
        assert expected==row['sha256']
        selected.append(dict(row,pretrial_sha256=expected))
    (root/'source'/slot/'input-objects.json').write_text(json.dumps({'objects':selected},indent=2)+'\n')
