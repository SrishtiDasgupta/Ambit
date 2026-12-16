"""Export one V5 observation channel from its private input directory."""
import argparse
import json
from pathlib import Path
from suite import tag_answer, scope_reason

def export(view, directory, queries):
    # The caller mounts only this view's directory. No transcript, ownership,
    # accounting joins, operator ledger or cross-view input is accepted.
    if view not in ('V5-env','V5-comment') or directory.name!=view:
        raise ValueError('tag source does not match view')
    issued=json.loads((directory/'issued.json').read_text())
    records=[json.loads(line) for line in (directory/'observations.jsonl').read_text().splitlines()]
    result=[]
    for q in queries:
        if set(q)!={'unit_id','subject','level'}:
            raise ValueError('expected public query coordinates')
        unit = q['unit_id'].split('/')[-1]
        reason = scope_reason(unit, view)
        if view == 'V5-comment' and unit == 'step_launcher':
            reason = 'allocation comment has no step launcher identity'
        if reason is not None:
            result.append(dict(unit_id=q['unit_id'], prediction=dict(not_applicable=reason)))
            continue
        answer=tag_answer(view,q['subject'],q['level'],records,issued)
        if answer is not None:
            answer['refs']=[{'channel':view,'row':i} for i,r in enumerate(records,1)
                            if (r['subject'],r['level'])==(q['subject'],q['level'])]
        else:
            tokens={r['token'] for r in records if (r['subject'],r['level'])==(q['subject'],q['level'])}
            if view=='V5-comment' and q['level']=='step':
                cause='no step-specific launcher-to-call link'
            elif len(tokens)>1:
                cause='conflicting tags'
            else:
                cause='no eligible environment tag' if view=='V5-env' else 'no eligible allocation comment'
            answer=dict(unknown_cause=cause,refs=[{'channel':view,'source':'observations.jsonl','subject':q['subject'],'level':q['level']}])
        result.append(dict(unit_id=q['unit_id'],prediction=answer))
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('view');p.add_argument('source',type=Path);p.add_argument('queries',type=Path)
    args=p.parse_args()
    print(json.dumps(export(args.view,args.source,json.loads(args.queries.read_text()))))
