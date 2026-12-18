"""Append the separately scheduled measured H population only after sealed scoring."""
from sweep import HERE,ROOT,SUITE,read,job_calls,save,score,worker_opens,last_writer
from pathlib import Path


def measured():
    for rep in range(1,6):
        p=SUITE/'window_h/results'/f'repetition-{rep}'
        if not read(p/'result.json')['passed']:raise ValueError(('unsuccessful repetition',rep))
        f=p/'tagged'
        data=read(f/'views/V4.json.gz')
        raw=ROOT/'temp'/('isc-campaign-shell-'+read(f/'source.json')['tag'])
        owners=job_calls(data,raw)
        final='/nfshome/ambit-projects/'+read(f/'source.json')['label']+'/h.dat'
        ops=worker_opens(raw)
        jobs={j['job']:j for j in data['jobs']}
        writes=[op for op in ops if op.get('write') and op.get('success') and op['host_path']==final]
        reads=[op for op in ops if op.get('read') and op.get('success') and op['host_path']==final and op['host']=='white-lion-node2']
        pairs=set()
        for r in reads:
            producer=last_writer(writes,r,jobs)
            pairs.add((owners.get(producer),owners.get(r['capture_job'])))
        rows=[r for r in read(f/'matrix.json') if r['view']=='V4']
        for row,t in zip(rows,read(f/'truth.json')['values'],strict=True):
            first=row['value']
            values=[first]*5
            if row['unit'] in ('h_container_open/operation_call','h_container_failed_open/operation_call') and first is None:
                write=row['unit'].startswith('h_container_open/')
                path='/data/h.dat' if write else '/data/missing'
                candidates={owners.get(op['capture_job']) for op in ops if op['host']=='white-lion-node1'
                            and op['host_path']==path and op.get('write' if write else 'read')}
                if len(candidates)==1:values[4]=candidates.pop()
            if row['unit'].endswith('/producer_consumer_pair'):
                values[4]=list(next(iter(pairs))) if len(pairs)==1 and None not in next(iter(pairs)) else None
            yield from score('suite-H',rep,row['unit'],t,first,values,row['verdict'])


if __name__=='__main__':save(list(measured()),HERE/'h-results')
