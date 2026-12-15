"""Re-adjudicate comparable fields against the same independent witness for every view."""
import json
from collections import Counter, defaultdict
from pathlib import Path
import sys


def compare(rows, submission_owners=None, trial_jobs=None):
    by_unit = defaultdict(list)
    for row in rows:
        by_unit[(row['question'],json.dumps(row['unit']))].append(row)
    result=[]
    for group in by_unit.values():
        fields=defaultdict(list)
        for row in group:
            refs=(row.get('diagnostics') or {}).get('empty_login_execution_witness') if row['question']=='Q3' else None
            if refs and row['question']=='Q3':
                fields['login executions (image multiplicities)'].append(dict(expected={},evidence=refs))
            for c in row.get('witness_checks',[]):
                if c.get('evidence'):
                    fields[c['field']].append(c)
        first = group[0]
        if first['question']=='Q7' and first['unit'][1:]==['submission call']:
            owner = (submission_owners or {}).get(first['unit'][0])
            if owner and owner[1]:
                fields['job submitting call'].append(dict(expected=owner[0], evidence=owner[1]))
        for row in group:
            source=row['value']
            resolved=row['label'] in ('resolved','declared')
            sub=[]
            for field, claims in sorted(fields.items()):
                truth={json.dumps(c['expected'],sort_keys=True) for c in claims}
                own=[c['observed'] for c in row.get('witness_checks',[]) if c['field']==field]
                actual=None
                if resolved and len(truth)==1:
                    if row['question']=='Q3' and isinstance(source,dict):
                        if field.startswith('submitted ') and 'submissions' in source:
                            actual=field.removeprefix('submitted ') in {str(j['job']) for j in source['submissions']}
                        if field=='login executions (image multiplicities)' and source.get('login_execs') is not None:
                            actual=dict(Counter(source['login_execs']))
                    elif field=='job submitting call':
                        actual=source
                    elif own and all(v==own[0] for v in own):
                        actual=own[0]
                    elif field=='host proxy endpoint' and isinstance(source,list):
                        expected=claims[0]['expected']
                        if expected in source: actual=expected
                expected=claims[0]['expected'] if len(truth)==1 else None
                outcome='unknown' if actual is None or expected is None else 'correct' if actual==expected else 'wrong'
                sub.append(dict(field=field, outcome=outcome,expected=expected,observed=actual,evidence=claims[0]['evidence']))
            if not resolved:
                status=row['label']
            elif any(s['outcome']=='wrong' for s in sub):
                status='wrong'
            elif (row['question']=='Q3' and trial_jobs is not None and
                  (row.get('diagnostics') or {}).get('empty_login_execution_witness') and
                  source=={'submissions':[], 'login_execs':[], 'allocations':[]} and
                  any(s['field']=='login executions (image multiplicities)' and s['outcome']=='correct' for s in sub)
                  and trial_jobs.issubset(submission_owners or {})):
                status='wrong' if any(submission_owners[j][0]==row['unit'][0] for j in trial_jobs) else 'correct'
            elif row.get('truth'):
                status=row['outcome']
            elif row['question']=='Q7' and any(s['field']=='job submitting call' and s['outcome']=='correct' for s in sub):
                status='correct'
            else:
                status='whole answer unverified'
            result.append(dict(question=row['question'],unit=row['unit'],view=row['view'],adjudication=status,
                               agreement=row['agreement'],label=row['label'],value=source,fields=sub))
    return result


if __name__=='__main__':
    rows=json.loads(Path(sys.argv[1]).read_bytes())['questions']['rows']
    for row in compare(rows): print(json.dumps(row,sort_keys=True))
