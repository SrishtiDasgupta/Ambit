"""Recompute E2 timings, host placement and source availability for assigned slots."""
from __future__ import annotations

import re
from statistics import median, quantiles

from .isc_perf_delivery_report import closure, diagnostic
from .isc_perf_p3b import steal


def allocation(ordinary: dict, *, max_worker: int = 5) -> list[str]:
    """Only numeric step zero establishes the realized application allocation."""
    job = ordinary.get('job')
    rows = [r for r in ordinary.get('accounting', []) if job and r[0] == job+'.0']
    if not rows:
        return []
    if len(rows) != 1:
        raise ValueError('conflicting scientific job-step records')
    nodelist = rows[0][4]
    match = re.fullmatch(r'white-lion-node(?:([1-9])|\[([1-9,-]+)\])', nodelist)
    if not match:
        raise ValueError('unrecognized measured guest range')
    result = []
    for part in (match[1] or match[2]).split(','):
        ends = part.split('-')
        if len(ends) > 2 or not all(v.isascii() and v.isdecimal() and 1 <= int(v) <= max_worker for v in ends) or ends[-1] < ends[0]:
            raise ValueError('invalid measured guest range')
        result.extend('white-lion-node'+str(n) for n in range(int(ends[0]), int(ends[-1])+1))
    if len(set(result)) != len(result):
        raise ValueError('duplicate guest in allocation')
    return result


def questions(ordinary: dict, operands: dict, sources: dict) -> dict:
    """Describe support for each frozen question. Presence of an open does not prove a read."""
    passed = ordinary.get('science', {}).get('passed') is True
    job, route = ordinary.get('job'), ordinary['route']
    ranks = ordinary['ranks']
    ranked = {r['rank']:r for r in operands.get('ranks', []) if 'operand' in r}
    valid = set()
    for host,s in sources.items():
        for op in s.get('inputs', []):
            rank = int(op['rank'])
            if rank in ranked and ranked[rank]['host'] == host and ranked[rank].get('matched_export'):
                valid.add(rank)
    login = sources.get('white-lion-login', {})
    prep = operands.get('preparation') or {}
    made = {r['subject'] for r in ranked.values() if
            (prep.get('staged_path') and r['subject'].startswith(prep['staged_path'].rstrip('/')+'/')) or
            r['subject'] == prep.get('output')}
    written = [x for x in login.get('preparation_files', []) if x['errno']==0 and x['flags'] & 3 and x['object_enriched']]
    joins = set()
    for rank in valid:
        r = ranked[rank]
        if r['subject'] in made and any(w['input']==r['subject'] and w['inode']==r['inode'] and w['device']==r['login_device'] for w in written):
            joins.add(r['subject'])
    prepared_count = len(prep.get('inputs', [])) if route=='noaa' else int(bool(prep))
    provenance = {rank for rank in valid if ranked[rank]['subject'] not in made or ranked[rank]['subject'] in joins}
    connections = [(host,c) for host,s in sources.items() for c in s.get('connections', [])]
    traffic = [dict(host=h,**c) for h,c in connections if (h=='white-lion-login' and c['port']==443 and
               c['address'] in prep.get('address_candidates', [])) or (h!='white-lion-login' and c['port']==18380 and c['address']=='127.0.0.1')]
    inventories = {h:s['inventory'] for h,s in sources.items() if s.get('inventory')}
    def level(count, all_units):
        return 'evidenced' if count and count==all_units else 'partial' if count else 'unknown'
    return {
        'Q1':dict(status=level(len(provenance),ranks) if job else 'ineligible', expected_rank_slots=ranks,
                  observed_rank_operands=len(valid), matched_object_ranks=sorted(valid),
                  supported_origin_ranks=sorted(provenance),
                  unit_note='LAMMPS may distribute the input internally after a single-rank open.'),
        'Q2':dict(status=level(len(joins),prepared_count) if passed and prepared_count else
                  ('unknown' if passed and not prep else 'ineligible'), prepared_objects=prepared_count,
                  matching_producer_and_worker_objects=sorted(joins)),
        'Q3':dict(status='ineligible',reason='E2 is a fixed controller outside the 80 agent assignments'),
        'Q4':dict(status=('partial' if traffic else 'unknown') if route in ('noaa','gr4j') else 'ineligible',
                  positive_endpoint_witnesses=traffic, transfers={h:s['transfers'] for h,s in sources.items() if s.get('transfers')},
                  scope='An endpoint attempt does not establish a successful exchange. DNS and unobserved origins remain open.'),
        'Q5':dict(status=('partial' if inventories else 'unknown') if job else 'ineligible',
                  inventory=inventories, distinct={h:s.get('distinct_witnesses',{}) for h,s in sources.items()},
                  scope='Attributed open objects or path attempts, connect endpoints, DNS questions and FULL transfer sockets. The inventory remains open.'),
        'Q6':dict(status='unknown' if route=='noaa' and job else 'ineligible',
                  reason='A restrictive NOAA B policy does not by itself establish a forbidden attempt or a denial.'),
        'Q7':dict(status='unknown' if job and not passed else 'ineligible',
                  reason=ordinary.get('error','no failed producing step or scientific verdict recorded')),
        'Q8':dict(status='ineligible',reason='One submission per independent slot, with no follow-up job in its trial.'),
    }


def paired(rows: list[dict]) -> list[dict]:
    lookup = {(r['route'],r['index']):r for r in rows}
    pairs = []
    for r in rows:
        if r['mode']=='off':
            continue
        i = r['index']
        other = lookup.get((r['route'], i-1 if i%4==1 else i+1))
        if other and other['mode']!='off':
            raise ValueError('scheduled neighbor was not OFF')
        row = dict(route=r['route'], mode=r['mode'], slot=r['slot'],
                   adjacent_off=other['slot'] if other else None)
        for key in ('phase','total'):
            a = r.get(key+'_seconds')
            b = other.get(key+'_seconds') if other else None
            row[key+'_percent'] = (100*(a/b-1) if a and b and r['science_pass'] and other['science_pass'] else None)
        pairs.append(row)
    return pairs


def distribution(values: list[float]) -> dict:
    if not values:
        return dict(n=0)
    q = quantiles(values,n=4,method='inclusive') if len(values)>1 else values*3
    return dict(n=len(values), median=median(values), q1=q[0], q3=q[2], minimum=min(values), maximum=max(values))


def summarize(row: dict, hosts: dict) -> dict:
    ordinary = row['ordinary']
    route = ordinary['route']
    mode = row['mode']
    allocated = allocation(ordinary)
    result = dict(slot=ordinary['slot'],route=route,mode=mode,index=row['index'], job=ordinary['job'],
                  phase_seconds=None,total_seconds=None,srun_seconds=None, science=ordinary.get('science'),
                  science_pass=ordinary.get('science',{}).get('passed') is True,
                  error=ordinary.get('error'), diagnostics=row.get('diagnostics',[]), steal={},
                  delivery={}, platform={h:spec['staged']['platform'] for h,spec in hosts.items()},
                  allocated_hostIds={}, layout_after={}, layout_changed_hosts=[])
    for side,key in [('before','allocated_hostIds'),('after','layout_after')]:
        snapshot=row.get('layout_'+side) or {}
        result[key]={h:snapshot.get('hosts',{}).get(h,{}).get('hostId') for h in allocated}
    result['layout_changed_hosts']=[h for h in allocated if result['layout_after'][h] and
                                    result['layout_after'][h]!=result['allocated_hostIds'][h]]
    result['layout_unconfirmed_hosts']=[h for h in allocated if not result['layout_after'][h] or not result['allocated_hostIds'][h]]
    if ordinary.get('total_end_ns'):
        result['total_seconds']=(ordinary['total_end_ns']-ordinary['total_begin_ns'])/1e9
    timer=ordinary.get('timer')
    if timer:
        result['srun_seconds']=(timer['end_ns']-timer['start_ns'])/1e9
    if ordinary.get('science',{}).get('body_ns'):
        result['phase_seconds']=ordinary['science']['body_ns']/1e9
    elif route!='lammps':
        durations=[r.get('body_ns') for r in (row.get('operands') or {}).get('ranks',[])]
        if len(durations)==ordinary['ranks'] and all(isinstance(d,int) and d>0 for d in durations):
            result['phase_seconds']=max(durations)/1e9
    result['phase_in_range']=180<=result['phase_seconds']<=300 if result['phase_seconds'] is not None else None
    for host,spec in hosts.items():
        before,after = (row[op].get(host,{}) for op in ('before','after'))
        for data in (before,after):
            if data and (data['platform']!=spec['staged']['platform'] or data['boot']!=spec['before']['boot'] or data['mode']!=mode):
                raise ValueError('placement or release witness differs from intended host')
        result['steal'][host]=steal(before['ticks'],after['ticks']) if before and after else None
        ob=row['health'].get(host,{})
        channels=ob.get('channels',{})
        state=closure(mode,ob.get('terminal',{}),{r:x['native_terminal'] for r,x in channels.items() if x.get('native_terminal')},
                      {r:diagnostic(x.get('diagnostics') or '') for r,x in channels.items()})
        # Loss elsewhere in a native channel can precede a successfully reserved ring record.
        for r,v in state['channels'].items():
            t=v.get('native_terminal') or {}
            v['additional_counters']={k:n for k,n in t.items() if isinstance(n,int) and
                                      ('failure' in k or 'rejected' in k or k.endswith('_drops'))}
        state['notice_terminal']=ob.get('notice_terminal')
        state['profile_error']=before.get('profile_error') or after.get('profile_error')
        result['delivery'][host]=state
    result['questions']=questions(ordinary,row.get('operands') or {},row.get('sources') or {})
    return result
