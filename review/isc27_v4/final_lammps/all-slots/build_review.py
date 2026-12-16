"""Publish the frozen replay, scientific rechecks and supporting records for one final slot."""
import base64
from collections import Counter
import csv
import gzip
import hashlib
import json
from pathlib import Path
import sys
import tarfile

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
REPO = BASE.parents[2]
TEMP = REPO / 'temp'
WORK = TEMP / 'final-lammps-dispatch'
SUITE = BASE.parent / 'delegation_suite'
sys.path[:0] = [str(REPO), str(SUITE), str(BASE.parent / 'reconciliation/smoke')]
from submission_review import acknowledged_owners, classify_routes, DIRECT
from adjudicate import compare
from component_report import PENDING_REFERENCE, component_rows, corroborated_owners, project_components
from login_evaluation import REFERENCE
from record import sidecars
from timing import project
from transcript_check import publish as transcript


def read(path):
    if path.suffix == '.gz':
        with gzip.open(path, 'rt') as stream:
            return json.load(stream)
    return json.loads(path.read_bytes())


def save(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + '\n')


def packed(path, rows):
    with path.open('wb') as f, gzip.GzipFile(fileobj=f, mode='wb',mtime=0,filename='') as stream:
        for r in rows:
            stream.write(json.dumps(r,separators=(',',':')).encode()+b'\n')


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def write_csv(path,columns,rows):
    with path.open('w',newline='') as f:
        writer=csv.writer(f,lineterminator='\n')
        writer.writerow(columns)
        writer.writerows(rows)


def corroboration_counts(rows, comparison):
    # The transcript checker emits exact executed-image comparisons only where an
    # image is present in its reference. Unmatched occurrences have no comparable claim.
    views = {}
    for r in rows:
        if r['question']=='Q3' and r['view'] in ('AMBIT','V4'):
            value=(r['value'] or {}).get('login_execs')
            views.setdefault(r['unit'][0],{})[r['view']]=Counter(value or [])
    with comparison.open() as f:
        claims=Counter((r['call'],json.loads(r['reference']),r['comparison'])
                       for r in csv.DictReader(f) if r['field']=='executed image')
    result=[]
    for call,pair in sorted(views.items()):
        left,right=pair['AMBIT'],pair['V4']
        for image in sorted(left.keys()|right.keys()):
            n=abs(left[image]-right[image])
            if not n:continue
            outcomes={key:claims[call,image,key] for key in ('agreement','contradiction')}
            if any(outcomes.values()):raise ValueError('Requires occurrence-specific matching')
            result.append((call,image,left[image],right[image],0,0,n))
    return result


def build(index):
    slot=f'h-v4-lammps-{100+index}'
    dst=HERE/slot
    dst.mkdir(exist_ok=True)
    inputs=TEMP/'final-reviews'/slot
    orig=WORK/'review/isc27_v4/stage_campaign/final_freeze/results'/slot
    inventory=read(TEMP/'final-scheduler-inventory.json')[slot]
    science=read(TEMP/(f'final-review-science-{index}.json' if index>=11 else 'final-review-science-1-10.json'))[slot]
    save(dst/'science.json',science)
    save(dst/'scheduler.json',inventory | {'science':science['original']})
    packet_file=orig/'packet.json'
    if packet_file.exists():
        packet=read(packet_file)
        if packet['trial']!=slot:raise ValueError(slot)
        save(dst/'packet.json',packet)
        save(dst/'closure.json',read(orig/'closure.json'))
        tag=packet['capture_tag']
        hashes=packet['archive_sha256']
    else:
        if index!=7:raise ValueError(f'No packet for {slot}')
        special=read(BASE/'slot7-shutdown/reviewed-incomplete.json')
        tag=special['capture_tag']
        hashes={k+'-evidence.tar.gz':v for k,v in special['archives'].items()}
        save(dst/'closure.json',special)
    raw=WORK/'temp'/('isc-campaign-shell-'+tag)
    if (raw/'public-slot').read_text().strip()!=slot:raise ValueError(slot)
    capture={}
    for name,pin in hashes.items():
        arc=raw/name
        if digest(arc)!=pin:raise ValueError(name)
        capture[name]={'sha256':pin,'scopes':sidecars(arc)}
    if len(capture)!=5:raise ValueError('Five host archives required')
    sources={'capture':capture,'launch':read(raw/'launch.json'),'controller_bundle_sha256':digest(raw/'controls.pyz'),
             'operator_journal_sha256':digest(raw/'operator-events.jsonl'),
             'analysis_status':'unavailable: incomplete login closure, no sealed replay manifest' if index==7 else 'replayed'}
    archive=raw/'white-lion-login-evidence.tar.gz'
    with tarfile.open(archive) as t:
        outcome=json.load(t.extractfile('harness/journal/hermes-outcome.json'))
    final=outcome.get('final_response') or outcome.get('final_answer')
    if not final:
        final=next((m.get('content') for m in reversed(outcome.get('messages',[])) if m.get('role')=='assistant' and m.get('content')),None)
    save(dst/'agent-final.json',{'answer':final,'source':'harness/journal/hermes-outcome.json','turn_exit_reason':outcome.get('turn_exit_reason')})
    window={'jobs':inventory['jobs']}
    save(dst/'timing.json',project(raw,WORK/'temp/isc-f23-prolog',window))
    if index!=7:
        provenance=read(inputs/'provenance.json.gz')
        if provenance['slot']!=slot or provenance['journal']!=sources['operator_journal_sha256']:raise ValueError(slot)
        sources['replay']=provenance
        rows=read(inputs/'answers.json.gz')
        metrics=read(inputs/'metrics.json.gz')
        reader=read(inputs/'reader.json.gz')
        if rows!=reader['questions']['rows'] or provenance['manifest']!=reader['input_manifest_sha256']:raise ValueError('Replay mismatch')
        if index<=4:
            encoded=WORK/'temp'/(slot+'.closure.b64')
            obs=json.loads(gzip.decompress(base64.b64decode(encoded.read_bytes())))
        else:
            obs=read(inputs/'observations.json.gz')
        if obs['slot']!=slot: raise ValueError('Observation export mismatch')
        jobs={j['job'] for j in inventory['jobs']}
        source=obs['ownership_sources']
        source['acknowledged_pending_srun']=acknowledged_owners(raw,outcome['messages'],{j['job']:j for j in window['jobs']},obs['scheduler_files'],source)
        classify_routes(metrics,source,obs['scheduler_files'],rows)
        owners=corroborated_owners(compare(rows),source)
        ledger=compare(rows,owners,jobs)
        independent_source = dict(source, acknowledged_pending_srun={})
        independent = compare(rows,corroborated_owners(compare(rows),independent_source),jobs)
        for full,ind in zip(ledger,independent):
            if full != ind:
                full['verdict_basis'] = PENDING_REFERENCE
        for group in (rows,ledger,independent):
            for r in group:
                if r['question']=='Q3':
                    r['login_verdict_basis']=REFERENCE
        packed(dst/'answers.jsonl.gz',rows)
        packed(dst/'independent-checks.jsonl.gz',independent)
        packed(dst/'reference-checks.jsonl.gz',[r for r in ledger if r.get('verdict_basis')==PENDING_REFERENCE])
        prior_path=TEMP/'revision-four-baseline'/slot/'answers.json.gz'
        if prior_path.is_file():
            previous=read(prior_path)
            assert [(r['question'],r['unit'],r['view']) for r in rows]==[(r['question'],r['unit'],r['view']) for r in previous]
            def results(answer_rows):
                judged=compare(answer_rows,owners,jobs)
                fields=component_rows(judged,jobs,owners)
                scores={(r['view'],r['question'],json.dumps(r['unit'],sort_keys=True),r['component']):r['outcome'] for r in fields}
                scores.update({(r['view'],r['question'],json.dumps(r['unit'],sort_keys=True),'whole answer'):r['adjudication'] for r in judged})
                return scores
            old,new=results(previous),results(rows)
            changes=[]
            for key in sorted(old.keys() | new.keys()):
                if old.get(key)!=new.get(key):
                    assert key[0]=='V4',key
                    changes.append((key[1],key[2],key[3],old.get(key),new.get(key)))
            write_csv(dst/'v4-parser-changes.csv',['question','unit','component','before','after'],changes)
        project_components(dst,ledger,jobs,obs['scheduler_files'],source)
        save(dst/'ownership.json',{k:obs[k] for k in ('job_calls','bindings','source_failures','missing_edges')})
        save(dst/'ownership-sources.json',source)
        save(dst/'metrics.json',metrics)
        save(dst/'job-graph.json',read(inputs/'job-graph.json.gz'))
        save(dst/'q8-descriptive.json',obs['q8'])
        packed(dst/'operations.jsonl.gz',obs['operations'])
        save(dst/'result-provenance.json',{'outputs':{name:digest(dst/name) for name in ('operations.jsonl.gz','independent-checks.jsonl.gz')}})
        transcript(dst,raw,dst)
        diffs=corroboration_counts(rows,dst/'transcript-comparison.csv')
        write_csv(dst/'execution-disagreements.csv',['call','image','AMBIT','V4','agreement','contradiction','no comparable claim'],diffs)
        sources['first_reader_sha256']=digest(orig/'reader.json')
        sources['first_metrics_sha256']=digest(orig/'metrics.json')
        reasons=Counter((r.get('unresolved_class') or 'unclassified',r.get('missing_edge') or '') for r in obs['operations'] if not r.get('call'))
        write_csv(dst/'unattributed.csv',['class','missing_edge','observations'],[(*k,v) for k,v in sorted(reasons.items())])
        write_csv(dst/'q5.csv',['view','job','category','label','measurements'],[(r['view'],*r['unit'],r['label'],json.dumps(r['value'])) for r in rows if r['question']=='Q5'])
        steps=[]
        for view,v in metrics['views'].items():
            for route in v['routes']:
                if route['route'] in ('srun steps',DIRECT):
                    for c in route['components']:
                        if '.' in str(c['job']):steps.append((view,c['job'],c.get('reported_call'),c.get('witnessed_call'),c['verdict'],json.dumps(route['witness'])))
        write_csv(dst/'step-calls.csv',['view','step','call','witness_call','verdict','evidence'],steps)
        save(dst/'q2-clock.json',reader['q2_synchronised_clock_v4'])
    sources['outputs']={str(p.relative_to(dst)):digest(p) for p in sorted(dst.rglob('*')) if p.is_file() and p!=dst/'provenance.json'}
    save(dst/'provenance.json',sources)


if __name__=='__main__':
    for argument in sys.argv[1:]:
        build(int(argument))
