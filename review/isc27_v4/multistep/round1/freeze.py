"""Bind the operational base, generated dispatch files, reader and measurement protocol."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import csv
here=Path(__file__).resolve().parent
repo=here.parents[3]
work=Path(sys.argv[1]).resolve()
sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
raw=subprocess.check_output(['git','-C',str(work),'ls-files','-mo','--exclude-standard','-z'])
files=[p.decode() for p in raw.split(b'\0') if p and not p.startswith(b'temp/') and not p.endswith(b'/round1/release.json')]
reader=json.loads((here/'reader.json').read_bytes())
subprocess.run(['git','merge-base','--is-ancestor','31de170d',reader['commit']],check=True)
for path,pin in reader['files'].items():
    if sha(repo/path)!=pin:raise ValueError(path)
rows=list(csv.DictReader((here/'replay.csv').open()))
if len({r['trial'] for r in rows})!=9 or any(int(r['source_failures']) for r in rows):raise ValueError('incomplete replay')
lock=dict(schema='ambit.multi-step.measurement-freeze.v1',reader=reader,
          operational_base=subprocess.check_output(['git','-C',str(work),'rev-parse','HEAD'],text=True).strip(),
          workload_sha256=sha(here.parent/'frozen-lammps-gr4j/release.json'),
          dispatch_files={name:sha(work/name) for name in sorted(files)},
          measurement_files={p.name:sha(p) for p in sorted(here.iterdir()) if p.is_file() and p.suffix in {'.py','.sh','.yml','.md','.csv','.json'} and p.name not in {'release.json','REPORT.md'}},
          replay_inputs={p.stem:sha(p) for p in sorted((repo/'temp'/('multi-reader-'+reader['commit'])).glob('*.b64'))})
if len(lock['replay_inputs'])!=9:raise ValueError('missing replay')
data=json.dumps(lock,indent=2,sort_keys=True)+'\n'
(here/'release.json').write_text(data)
(work/here.relative_to(repo)/'release.json').write_text(data)
print(hashlib.sha256(data.encode()).hexdigest())
