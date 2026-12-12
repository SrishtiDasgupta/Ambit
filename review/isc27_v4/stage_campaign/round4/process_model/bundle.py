"""Overlay only the process model corrections on the reviewed scoring source."""
import hashlib
from pathlib import Path
import subprocess
import sys
import tarfile

here = Path(__file__).resolve().parent
repo = next(p for p in here.parents if (p/'.git').is_dir())
stage = Path(sys.argv[1]).resolve()
stage.mkdir(parents=True, exist_ok=True)
base = '65240bdb'
subprocess.run([sys.executable, here.parent/'reader-review/bundle.py', base, stage/'base.tgz'], check=True)
with tarfile.open(stage/'base.tgz') as archive:
    archive.extractall(stage)
for name in ['isc_campaign_process_groups.py','isc_campaign_worker_tree.py','isc_campaign_v4_normalize.py']:
    path = Path('src/ambit')/name
    data = (repo/path).read_bytes()
    if name.endswith('_normalize.py'):
        # Other concurrent work changes filesystem identity. Apply only the
        # process-model diff to the frozen normalizer.
        diff = subprocess.check_output(['git','diff','-U3',base,'--',str(path)], cwd=repo).decode()
        import re
        header, *hunks = re.split(r'(?m)(?=^@@ )',diff)
        selected = [h for h in hunks if any(token in h for token in ('+from .isc_campaign_process_groups','+    groups = ProcessGroups','+    tree = WorkerTree','+        ancestry = groups.ancestry'))]
        subprocess.run(['patch','-s','-p1'], input=(header+''.join(selected)).encode(), cwd=stage,check=True)
    else:
        (stage/path).write_bytes(data)
bundle = stage/'reader.tgz'
with tarfile.open(bundle,'w:gz') as archive:
    for folder in ('src','source','review','replay.py'):
        archive.add(stage/folder,arcname=folder)
print(hashlib.sha256(bundle.read_bytes()).hexdigest()[:12])
