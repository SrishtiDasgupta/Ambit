import csv
import json
from pathlib import Path
import pytest
from build_review import HERE,WORK,read
from submission_review import acknowledged_owners
from validate import AGGREGATE_HEADER,check_aggregate
import tarfile


def test_header_count_and_basis(tmp_path):
    p=tmp_path/'counts.csv'
    row=['scheduled','ordinary','V4','Q3','login executions','wrong','2','reference reconstruction']
    source=[dict(slot='1',view='V4',question='Q3',component='login executions',verdict='wrong',units='2',login_verdict_basis='reference reconstruction')]
    trials=[dict(slot='1',population='scheduled',workflow='ordinary')]
    def emit(header,data):
        with p.open('w') as f:csv.writer(f).writerows([header,data])
    emit(AGGREGATE_HEADER,row)
    check_aggregate(p,source,trials)
    emit(AGGREGATE_HEADER,row[:-2]+row[-2:][::-1])
    with pytest.raises(ValueError):check_aggregate(p,source,trials)
    emit(AGGREGATE_HEADER[::-1],row)
    with pytest.raises(ValueError):check_aggregate(p,source,trials)


def test_sealed_pending_ack_and_negative_controls():
    folder=HERE/'h-v4-lammps-111'
    raw=WORK/'temp'/('isc-campaign-shell-'+read(folder/'packet.json')['capture_tag'])
    if not raw.exists():pytest.skip('operator custody required')
    source=read(folder/'ownership-sources.json')
    jobs={r['job']:r for r in read(folder/'scheduler.json')['jobs']}
    files={'scheduler/'+p.name:p.read_text() for p in (folder/'scheduler').glob('*.psv')}
    with tarfile.open(raw/'white-lion-login-evidence.tar.gz') as t:
        messages=json.load(t.extractfile('harness/journal/hermes-outcome.json'))['messages']
    assert set(acknowledged_owners(raw,messages,jobs,files,source))=={'17038','17039'}
    assert not acknowledged_owners(raw,messages,jobs,{},source)
    assert not acknowledged_owners(raw,messages,jobs,files,{'launch_execs':{}})
    swapped=[dict(m,content=m['content'].replace('17038','17039')) if m.get('role')=='tool' and '17038' in m.get('content','') else m for m in messages]
    assert '17038' not in acknowledged_owners(raw,swapped,jobs,files,source)


def test_step_route_uses_launcher_host_and_handles_conflict():
    from submission_review import classify_routes,DIRECT
    def receipt(host,i):
        return dict(status='received',kind='step',launcher='srun',step=1,job=50,host=host,pid=90,index=i,scheduler_step=[host,90])
    for records,expected in [([receipt('white-lion-login',0)],DIRECT),([receipt('white-lion-node1',0)],'srun steps'),
                             ([receipt('white-lion-login',0),receipt('white-lion-node1',1)],'srun steps')]:
        route=dict(route='srun steps',jobs=['50','50.1'],prediction={'refs':[]},witness={'refs':[]})
        m={'views':{'AMBIT':{'routes':[route],'routes_without_positive_evidence':[]}}}
        classify_routes(m,{'receipts':records},{},[])
        assert route['route']==expected
