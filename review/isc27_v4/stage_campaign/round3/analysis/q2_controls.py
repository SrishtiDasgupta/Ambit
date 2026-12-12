"""Offline regression for earlier-job producers and write-only worker consumers."""
from q2_clock import scan_pairs

calls={'A':{'dispatch_ns':1,'returned_ns':2},'B':{'dispatch_ns':3,'returned_ns':4}}
owners={'101':'A','102':'B'}
def opened(job,host,at,read,mutation,shared):
    return dict(job=job,host=host,boot='boot-'+host,id=f'{job}/{at}',operation='open',at=at,returned_at=at+1,
                success=True,read=read,write=mutation,mutation=mutation,flags=577 if mutation else 0,
                path='/project/x',host_path='/project/x',shared_path=shared,evidence={'ordinal':at})
def exec_anchor(host):
    return dict(operation='exec',host=host,boot='boot-'+host,at=1,realtime_min_ns=1001,realtime_max_ns=1002)
writer=opened('101','w1',10,False,True,True)
reader=opened('102','w2',25,True,False,True)
def scan(*ops):
    return scan_pairs(calls,[exec_anchor('w1'),exec_anchor('w2'),*ops],owners)['pairs']
rows=scan(writer,reader)
assert len(rows)==1 and rows[0]['producer_job']=='101' and rows[0]['latest_observed_producer']
assert rows[0]['byte_consumption']=='unknown'
assert not scan(writer,dict(reader,read=False,write=True))
assert not scan(writer,dict(reader,shared_path=False))
assert not scan(writer,dict(reader,success=False))
assert not scan(writer,dict(reader,at=3,returned_at=4))
print('Earlier-job writer, cross-worker clocks, write-only, local path, failure and reverse-time controls passed.')
