"""Score realized scripted login payloads. The private key is never passed to view readers."""
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import sys

VIEWS=('V1','V2','V3','V4','host/time','V5-env','V5-comment','AMBIT')
PHASES=('all','pre-return','post-return')
REFERENCE='reference reconstruction'


def compare_field(claim, reference):
    if claim is None or reference is None:
        return 'no comparable claim'
    return 'agreement' if claim==reference and type(claim)==type(reference) else 'contradiction'


def score_payloads(manifest: dict, ledger: dict, answers: dict) -> list:
    """Compare complete multisets from each view, preserving silent and unfulfilled calls."""
    calls=manifest['calls']
    images=set(manifest['payloads'])
    actions={a['nonce']:a for a in manifest['actions']}
    if (len(set(calls))!=len(calls) or len(actions)!=len(manifest['actions']) or not images
            or any(a['call'] not in calls or a['image'] not in images for a in actions.values())):
        raise ValueError('Malformed scripted manifest')
    if set(answers)-set(VIEWS) or any(set(by_call)-set(calls) for by_call in answers.values()):
        raise ValueError('Prediction names a view or call outside the manifest')
    complete=(ledger['closed'] is True and ledger['host']==manifest['host'] and ledger['boot']==manifest['boot']
              and set(ledger['calls'])==set(calls))
    receipts={}
    for ack in ledger['actions']:
        nonce=ack['nonce']
        if nonce not in actions or nonce in receipts:
            raise ValueError('Undeclared or duplicate payload acknowledgement')
        receipts[nonce]=ack
    rows=[]
    for call in calls:
        bounds=ledger['calls'].get(call)
        valid=complete and isinstance(bounds,list) and len(bounds)==2 and all(type(t)==int for t in bounds) and 0<bounds[0]<=bounds[1]
        truth={p:Counter() for p in PHASES}
        timed=valid
        for nonce,a in actions.items():
            if a['call']!=call:
                continue
            ack=receipts.get(nonce)
            if (not valid or not ack or ack.get('image')!=a['image'] or type(ack.get('pid'))!=int or ack['pid']<=0
                    or not all(type(ack.get(k))==int for k in ('release_ns','ack_ns'))
                    or not bounds[0]<=ack['release_ns']<=ack['ack_ns']):
                valid=False
                continue
            truth['all'][a['image']]+=1
            if ack['ack_ns']<=bounds[1]:
                truth['pre-return'][a['image']]+=1
            elif ack['release_ns']>bounds[1]:
                truth['post-return'][a['image']]+=1
            else:
                timed=False
        for view in VIEWS:
            prediction=answers.get(view,{}).get(call,{})
            events=prediction.get('events')
            supplied=(prediction.get('complete') is True and bool(prediction.get('evidence'))
                      and isinstance(events,list) and all(isinstance(e,dict) and isinstance(e.get('image'),str) for e in events))
            payload=[e for e in events if e['image'] in images] if supplied else []
            observed={p:Counter() for p in PHASES}
            located=supplied and bool(bounds)
            for e in payload:
                observed['all'][e['image']]+=1
                if type(e.get('at'))!=int or not valid or e['at']<bounds[0]:
                    located=False
                else:
                    phase='post-return' if e['at']>bounds[1] else 'pre-return'
                    observed[phase][e['image']]+=1
            for phase in PHASES:
                expected=dict(truth[phase]) if valid and (phase=='all' or timed) else None
                actual=dict(observed[phase]) if supplied and (phase=='all' or located) else None
                verdict='unknown' if None in (expected,actual) else 'correct' if expected==actual else 'wrong'
                rows.append(dict(population=manifest['population'],repetition=manifest['repetition'],call=call,
                                 view=view,phase=phase,expected=expected,observed=actual,verdict=verdict,
                                 truth_available=expected is not None, basis='scripted payload acknowledgements',evidence=prediction.get('evidence',[])))
    return rows


def q3_predictions(rows: list, manifest: dict, event_index: dict) -> dict:
    """Accept separate, masked per-view Q3 rows. Preserve unknown and partial sets."""
    predictions={v:{} for v in VIEWS}
    for r in rows:
        if r['question']!='Q3':
            continue
        view,call=r['view'],r['unit'][0]
        if call in predictions[view]:
            raise ValueError('Repeated view/call answer')
        value=r.get('value') or {}
        names=value.get('login_execs')
        events=value.get('login_exec_events')
        if events is not None:
            # Timed predictions must identify the clock and machine they refer to.
            if value.get('login_exec_clock')!={k:manifest[k] for k in ('host','boot','clock')}:
                events=[{'image':e['image']} for e in events]
        if events is None and isinstance(names,list):
            # Recover times only from the view's own cited login exec observations.
            cited={}
            for ref in r.get('evidence',[]):
                if not isinstance(ref,dict):
                    continue
                key=(ref.get('source_sha256'),ref.get('ordinal'))
                if key in event_index:
                    cited[key]=event_index[key]
            if cited and Counter(e['image'] for e in cited.values())==Counter(names):
                events=list(cited.values())
            else:
                events=[{'image':n} for n in names]
        elif events is not None and names is not None and Counter(names)!=Counter(e['image'] for e in events):
            raise ValueError('Timed and untimed execution sets disagree')
        predictions[view][call]=dict(events=events,evidence=r.get('evidence',[]),
            complete=r.get('label') in ('resolved','declared') and value.get('completeness')!='unknown')
    return predictions


def score_files(manifest_path,ledger_path,views_path,out,operations=None):
    inputs=[p.read_bytes() for p in (manifest_path,ledger_path,views_path)]
    manifest,ledger,views=map(json.loads,inputs)
    pins=[hashlib.sha256(raw).hexdigest() for raw in inputs]
    if ledger['manifest_sha256']!=pins[0]:
        raise ValueError('Realization ledger belongs to a different manifest')
    index={}
    if operations:
        import gzip
        with gzip.open(operations,'rt') as f:
            for op in map(json.loads,f):
                if (op['operation'] in ('exec','process_exec') and op.get('capture_job') is None
                        and op['host']==manifest['host'] and op['boot']==manifest['boot'] and manifest['clock']=='CLOCK_BOOTTIME'):
                    ref=op['evidence']
                    key=(ref['source_sha256'],ref['ordinal'])
                    if key in index:
                        raise ValueError('Duplicate login observation')
                    index[key]=dict(image=op['filename'],at=op['at'])
    rows=score_payloads(manifest,ledger,q3_predictions(views,manifest,index))
    out.mkdir(parents=True,exist_ok=True)
    (out/'units.json').write_text(json.dumps(rows,sort_keys=True,indent=2)+'\n')
    counts=Counter((r['view'],r['phase'],r['verdict'] if r['truth_available'] else 'missing truth') for r in rows)
    with (out/'matrix.csv').open('w',newline='') as f:
        writer=csv.writer(f);writer.writerow(['view','phase','correct','wrong','unknown','missing truth'])
        for view in VIEWS:
            for phase in PHASES:
                writer.writerow([view,phase,*[counts[view,phase,v] for v in ('correct','wrong','unknown','missing truth')]])
    sources=dict(zip(('manifest','ledger','view_answers'),pins))
    if operations:
        sources['operations']=hashlib.sha256(operations.read_bytes()).hexdigest()
    (out/'input-pins.json').write_text(json.dumps(sources,indent=2)+'\n')


if __name__=='__main__':
    score_files(*map(Path,sys.argv[1:]))
