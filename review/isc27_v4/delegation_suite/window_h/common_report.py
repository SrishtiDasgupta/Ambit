"""Use the main suite release to check and publish each container arm."""
import json
from pathlib import Path
from unittest.mock import patch

from build import SUITE
from ledger import read_sealed
from policy import site_policy
from qualification import CAUSES, check_scheduler
from report_block import score_window
from verify_window import verify
from window_report import storage_samples

from score import SCOPE


def shared_checks(raw,out,sub,plan):
    reader=json.loads((out/'reader.json').read_bytes())
    if reader['stop_events']:
        raise ValueError(reader['stop_events'])
    samples=storage_samples((sub/'storage.log').read_text())
    pins={h+'-evidence.tar.gz':r['archive_sha256'] for h,r in reader['launcher_coverage'].items()}
    sources=verify(raw,list(plan['calls'].values()),pins,samples)
    rows=read_sealed(out/'suite-ledger.jsonl',(sub/'suite-ledger.sha256').read_text().strip())
    jobs=[]
    for row in rows:
        if row['source']=='scheduler' and row['action'].endswith('.steps'):
            job=row['action'].split('.')[0]
            record,=[line.split('|',10) for line in row['evidence']['rows'] if line.split('|',1)[0]==job]
            jobs.append(dict(job=job,state=record[1],start=record[8],end=record[9]))
    timeout=any(r['evidence']['payload'].get('timed_out') or r['evidence']['payload'].get('exit_code')==124
                for r in rows if r['source']=='script-return')
    check_scheduler(site_policy((SUITE/'qualification-site.txt').read_text()),jobs,timeout)
    return sources


def common_scores(matrix,truth,refs):
    rows=[]
    facts={}
    exports={}
    allowed={}
    for i,unit in enumerate(SCOPE['units']):
        pattern,relation=unit.split('/')
        facts[unit]=dict(value=truth[i],refs=['operator-ledger:'+str(n) for n in refs])
        caps={}
        allowed[unit]={}
        for v in SCOPE['views']:
            caps[v]=dict(applicable=i in SCOPE['applicable_units'][v],reason='not applicable')
            allowed[unit][v]=[SCOPE['expected_unknown'].get(v,{}).get(str(i))]
        rows.append(dict(pattern=pattern,unit=relation,views=SCOPE['views'],applicability=caps))
    for r in matrix:
        evidence=r['evidence']
        if r['cause']=='not applicable':pred=dict(not_applicable='not applicable')
        elif r['value'] is None:
            pred=dict(unknown_cause=r['cause'],refs=evidence or [r['view']+'.json.gz#operations'])
        else:pred=dict(value=r['value'],refs=evidence)
        exports.setdefault(r['view'],{})[r['unit']]=pred
    # The frozen main function obtains its expected causes from this registry.
    # Extend it only within this single offline H scoring call.
    with patch.dict(CAUSES,allowed):
        verdicts=score_window(rows,facts,exports)
    lookup={(r['view'],r['unit']):r['verdict'] for r in verdicts}
    if any(lookup[r['view'],r['unit']]!=r['verdict'] for r in matrix):
        raise ValueError('H and main-suite adjudication differ')
    return exports,verdicts


def marginal_exports(sub,raw,dest):
    """H has no applicable tag units; validate the same isolated exporter inputs."""
    import shutil
    from tag_export import export
    for view in ('V5-env','V5-comment'):
        if not (raw/view/'issued.json').exists():continue
        output=dest/'tag-marginals'/view
        output.mkdir(parents=True)
        observations=(sub/'scheduler-fields'/view if view=='V5-comment' else sub/view)/'observations.jsonl'
        shutil.copyfile(raw/view/'issued.json',output/'issued.json')
        shutil.copyfile(observations,output/'observations.jsonl')
        if SCOPE['applicable_units'][view]:raise ValueError('H tag scope changed')
        (output/'marginal.json').write_text(json.dumps(export(view,output,[])))
