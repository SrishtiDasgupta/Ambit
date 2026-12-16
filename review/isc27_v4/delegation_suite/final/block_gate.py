"""Report qualification differences before any measured block can be authorized."""
import json
from pathlib import Path
import sys
from qualification import check_scheduler,overlap
from report_block import score_window, totals
from suite import scope
from verify_window import parity,fail_open_control,verify

def assess(directory):
    errors=[]
    summary={}
    def load(p):return json.loads(p.read_bytes())
    for arm in ('untagged','tagged'):
        summary[arm]={k:{} for k in ('scheduling','exit_states','output_digests','user_comments','science')}
        summary[arm]['verdicts']=[]
        for w in 'ABCDE':
            sub=directory/arm/w
            try:
                info=load(sub/'realization.json')
                rows=[dict(r) for r in scope() if r['window']==w]
                if arm=='untagged':
                    for r in rows:r['views']=[v for v in r['views'] if not v.startswith('V5-')]
                peak=check_scheduler(info['policy'],info['jobs'],info['timed_out'])
                verify(Path(info['raw']),info['planned_calls'],info['archive_digests'],info['storage'])
                if w=='C':
                    overlap(*(load(sub/(name+'.json')) for name in ('parent-start','peer-start','child-submitted','peer-finished')))
                scores=score_window(rows,load(sub/'truth.json'),load(sub/'exports.json'))
                for k in ('scheduling','exit_states','output_digests','user_comments','science'):
                    summary[arm][k][w]=info['parity'][k]
                summary[arm]['verdicts'].extend(scores)
            except (OSError,ValueError,TypeError,KeyError) as error:
                errors.append(dict(arm=arm,window=w,error=str(error)))
        summary[arm]['counts_by_view'] = totals(summary[arm]['verdicts'])
    try:
        g=load(directory/'gate-fail-open.json')
        fail_open_control(g['receipts'],g['ready'],g['job'])
    except (OSError,ValueError,KeyError) as error:errors.append(dict(gate='fail-open',error=str(error)))
    try:parity(summary['untagged'],summary['tagged'])
    except ValueError as error:errors.append(dict(gate='parity',error=str(error)))
    return dict(passed=not errors,errors=errors,arms=summary)

if __name__=='__main__':
    directory=Path(sys.argv[1])
    result=assess(directory)
    with (directory/'qualification-report.json').open('x') as out:json.dump(result,out,indent=2)
    sys.exit(0 if result['passed'] else 1)
