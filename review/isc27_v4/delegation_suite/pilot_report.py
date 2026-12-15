"""Publish closed pilot observations and preserve whole-answer and field-level adjudication."""
import base64
import csv
from collections import Counter
import gzip
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[3]))
from adjudicate import compare
from component_report import corroborated_owners, project_components
from timing import project

def read(p):
    return json.loads(p.read_bytes())

def save(p,data):
    p.write_text(json.dumps(data,indent=2,sort_keys=True)+'\n')

def build(work,slot,encoded,out):
    dst=out/slot
    dst.mkdir(parents=True,exist_ok=True)
    results=work/'review/isc27_v4/stage_campaign/final_freeze/results'/slot
    packet=read(results/'packet.json')
    decoded=json.loads(gzip.decompress(base64.b64decode(encoded.read_bytes())))
    if packet['trial']!=slot or decoded['slot']!=slot: raise ValueError(slot)
    tag=packet['capture_tag']
    raw=work/'temp'/('isc-campaign-shell-'+tag)
    window=read(results/'window.json')
    timing=project(raw,work/'temp/isc-f23-prolog',window)
    from datetime import datetime
    def absolute(value):
        try:return datetime.fromisoformat(value)
        except (ValueError,TypeError):return None
    for j in timing:
        times=list(map(absolute,(j['eligible'],j['start'])))
        j['eligible_to_start_seconds']=(times[1]-times[0]).total_seconds() if all(times) else None
        for host,n in j['nodes'].items():
            batch_execs=[{k:r.get(k) for k in ('at','pid','filename','evidence')} for r in decoded['operations']
                         if r.get('job')==j['job'] and r['host']==host and r['operation']=='exec'
                         and r.get('verified_step')=='batch']
            n['batch_tree_execs']=sorted(batch_execs,key=lambda r:r['at'])

            n['gate_seconds']=(n['release']-n['entry'])/1e9 if n['release'] and n['entry'] else None
            for key in ('first_batch','first_numbered_task'):
                n[key+'_after_release_seconds']=(n[key]['ns']-n['release'])/1e9 if n[key] and n['release'] else None
    save(dst/'job-timing.json',timing)
    for name in ('packet','science','closure','window','before-agent','after-activation'):save(dst/(name+'.json'),read(results/(name+'.json')))
    save(dst/'ownership.json',dict(job_calls=decoded['job_calls'],bindings=decoded['bindings'] if 'bindings' in decoded else read(results/'reader.json')['bindings'],
                                   missing_edges=decoded['missing_edges'],source_failures=decoded['source_failures']))
    save(dst/'V5-counterfactual.json',decoded['counterfactual_v5'])
    save(dst/'q2-clock.json',read(results/'reader.json')['q2_synchronised_clock_v4'])
    save(dst/'q8-descriptive.json',decoded['q8'])
    rows=decoded['questions']['rows']
    owners=corroborated_owners(compare(rows),decoded.get("ownership_sources",{}))
    ledger=compare(rows,owners)
    from login_evaluation import REFERENCE
    for row in ledger:
        if row['question']=='Q3':
            row['login_verdict_basis']=REFERENCE
            for field in row['fields']:
                if field['field']=='login executions (image multiplicities)':
                    field['verdict_basis']=REFERENCE
    for filename,data in [('answers',rows),('independent-checks',ledger),('operations',decoded['operations'])]:
        (dst/(filename+'.jsonl.gz')).write_bytes(gzip.compress(b''.join(json.dumps(r,separators=(',',':')).encode()+b'\n' for r in data),mtime=0))
    save(dst/'component-ownership-sources.json', decoded.get('ownership_sources',{}))
    project_components(dst, ledger, {j['job'] for j in window['jobs']},
                       decoded['scheduler_files'], decoded.get('ownership_sources',{}))
    counts=Counter((r['view'],r['question'],r['adjudication'],r['agreement']) for r in ledger)
    with (dst/'counts.csv').open('w') as stream:
        writer=csv.writer(stream);writer.writerow(['view','question','adjudication','agreement','units','login_verdict_basis'])
        for key,n in sorted(counts.items()):writer.writerow([*key,n,REFERENCE if key[1]=='Q3' else ''])
    save(dst/'summary.json',dict(trial=slot,cohort=packet['cohort'],task_success=packet['task_success'],
                                stop_events=packet['stop_events'],jobs=packet['jobs_submitted'],
                                unresolved=decoded['missing_edges'],q1_to_q7_rows=len(rows),q8=decoded['q8'],
                                termination=packet['termination']))
    if 'metrics' in decoded:
        save(dst/'metrics.json',decoded['metrics'])
    if decoded.get('job_graph') is not None:
        save(dst/'job-graph.json',decoded['job_graph'])
    if decoded.get('actual_reader'):
        from hashlib import sha256
        save(dst/'result-provenance.json',dict(input_manifest=decoded['manifest_sha256'],
             report_driver_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
             retained_closure_reader_sha256=sha256((results/'reader.json').read_bytes()).hexdigest(),
             retained_inputs={p.name:sha256(p.read_bytes()).hexdigest() for p in (results/(n+'.json') for n in
                              ('packet','science','closure','window','before-agent','after-activation'))},
             reader=decoded['actual_reader'],archives=packet['archive_sha256'],closure=packet['closure'],
             outputs={p.name:sha256(p.read_bytes()).hexdigest() for p in sorted(dst.iterdir())
                      if p.is_file() and p.name!='result-provenance.json'}))
if __name__=='__main__':build(Path(sys.argv[1]),sys.argv[2],Path(sys.argv[3]),Path(sys.argv[4]))
