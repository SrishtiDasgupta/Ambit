"""Compare complete paired populations and require evidence of the realized workload."""
import json
from pathlib import Path

CAUSES=json.loads(Path(__file__).with_name('expected-causes.json').read_text())
def compare_pairs(control,tagged,required):
    return [(key,control.get(key),tagged.get(key)) for key in sorted(required|control.keys()|tagged.keys())
            if key not in required or key not in control or key not in tagged or control[key]!=tagged[key]]

def check_cause(unit,view,cause,refs):
    allowed=(json.loads(Path(__file__).with_name('g-expected-causes.json').read_bytes())
             if unit.startswith('g_') else CAUSES)[unit][view]
    if not refs or cause not in allowed:
        raise ValueError(f'{unit} {view}: observed unknown cause {cause!r}, expected {allowed}, evidence={refs}')

def overlap(parent_started,peer_started,child_submit,peer_finished):
    rows=[parent_started,peer_started,child_submit,peer_finished]
    if ({r['host'] for r in rows}!={'white-lion-node1'} or len({r['boot'] for r in rows})!=1 or
        not rows[0]['boot'] or rows[0]['job']==rows[1]['job'] or rows[0]['job']!=rows[2]['job'] or
        rows[1]['job']!=rows[3]['job'] or not max(rows[0]['at'],rows[1]['at'])<rows[2]['at']<rows[3]['at']):
        raise ValueError('node1 overlap at child submission unproven')

def check_scheduler(policy,jobs,tool_timed_out):
    if (policy['limit']!=3 or policy['partition']!='ambit' or policy['sharing'] in ('','EXCLUSIVE','UNKNOWN')
        or not policy.get('selection') or tool_timed_out):
        raise ValueError('invalid scheduler policy or terminal timeout')
    events=[]
    seen=set()
    for r in jobs:
        if r['job'] in seen or r['state']=='TIMEOUT':raise ValueError('duplicate job or scheduler timeout')
        seen.add(r['job'])
        if r['start'] is None:
            if not r['state'].startswith('CANCELLED'):raise ValueError('unaccounted job')
            continue
        if r['end'] is None or r['end']<r['start']:raise ValueError('unclosed job')
        if r['end']>r['start']:events.extend([(r['start'],1),(r['end'],-1)])
    active=peak=0
    for _,change in sorted(events):
        active+=change
        peak=max(peak,active)
    if peak>3:raise ValueError('more than three simultaneous allocations')
    return peak
