"""Generate the test report after the pinned exporter has produced its provenance receipt."""
import csv,hashlib,json,sys
from collections import Counter
from pathlib import Path
here=Path(__file__).resolve().parent
repo=here.parents[4]
sys.path.insert(0,str(here.parent))
from record import read,sidecars
from summary import summarize
slot='h-v4-lammps-84'
dst=here/'results'/slot
packet=read(dst/'packet.json')
work=repo/'temp/reconciliation-smoke84'
raw=work/'temp'/('isc-campaign-shell-'+packet['capture_tag'])
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
captures={}
for n,h in packet['archive_sha256'].items():
    assert sha(raw/n)==h
    captures[n]=dict(archive=h,scopes=sidecars(raw/n))
prov=read(dst/'result-provenance.json')
for n,h in prov['outputs'].items():assert sha(dst/n)==h
ledger=dict(classification='test',eligible_for_counts=False,slot=slot,release=sha(here/'lammps-release.json'),
            reader=read(here.parent.parent/'reader-package.json'),launch=read(raw/'launch.json'),
            captures=captures,closure=packet['closure'],outputs=prov['outputs'],input_manifest=prov['input_manifest'])
(dst/'test-ledger.json').write_text(json.dumps(ledger,indent=2,sort_keys=True)+'\n')
data=summarize(dst)
(here/'lammps-result.json').write_text(json.dumps(data,indent=2,sort_keys=True)+'\n')
notes=['# LAMMPS test 84','',f"Science success: {packet['task_success']}. Submitted jobs: {packet['jobs_submitted']}. Stop events: {packet['stop_events']}.",'','| Host archive | Captured scope | Sealed NFS handle/domain and closed |','|---|---|---|']
for n,c in captures.items():
    if not c['scopes']:notes.append(f'|{n}|No captured scope|Unexercised|')
    for s in c['scopes']:notes.append(f"|{n}|{s['directory']}|{bool(s['selected'] and s['sidecar_sha256'] and s['domain_sha256'] and s['closed'])}|")
notes+=['','| View | Jobs | Reported routes | Cross-node producer/consumer pairs |','|---|---:|---|---:|']
for view,m in data['views'].items():
    pairs=[e for es in data['cross_node_evidence'].get(view,{}).values() for e in es if e['cross_node']]
    notes.append(f"|{view}|{m['job_count']}|{', '.join(sorted(set(r['route'] for r in m['routes'] if r['prediction']))) or 'None'}|{len(pairs) if view in ('AMBIT','V4') else 'See metrics'}|")
notes+=['','[Per-view component verdicts](results/h-v4-lammps-84/review-counts.csv) · [Lineage and route evidence](results/h-v4-lammps-84/metrics.json) · [Per-open relations](lammps-result.json) · [Provenance and sidecar hashes](results/h-v4-lammps-84/test-ledger.json)']
(here/'LAMMPS.md').write_text('\n'.join(notes)+'\n')
