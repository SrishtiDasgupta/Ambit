import pytest
from metrics import artifact_edges, continuation_routes
from report_metrics import batch_step_origin, view_candidates


def op(i, job, at, write, *, host='node1', path='/work/a', inode=5):
    return dict(id=str(i), host=host, boot=host, at=at, returned_at=at+1,
                read=not write, write=write, mutation=False, operation='open',
                success=True, regular=None, host_path=path, object_id=[1,2,3,4,inode],
                nfs_identity=['server',2049,'fs',36,str(inode)], job=job,
                tree={'step':'0'}, call='call'+job, capture_job=job)


@pytest.mark.parametrize('view',['AMBIT','V4'])
def test_local_version_and_remote_writer_veto(view):
    rows=[op(1,'1',2,True),op(2,'2',5,True),op(3,'3',8,False)]
    owners={str(j):'call'+str(j) for j in (1,2,3)}
    def edge():
        return next(e for e in artifact_edges('/work/a',rows,view,owners,[]) if e['read']=='3')
    assert edge()['producer']==['2','call2']
    assert continuation_routes([edge()],{'2':'a','3':'b'})[0]['jobs']==['2','3']
    assert not continuation_routes([edge()],{'2':'b','3':'a'})
    rows.append(op(4,'4',12,True,host='node2'))
    assert edge()['producer'] is None
    assert continuation_routes([edge()],{'2':'a','3':'b'})==[]


def test_identity_alias_and_replacement():
    rows=[op(1,'1',1,True,path='/work/alias'),op(2,'2',4,True,inode=6),op(3,'3',7,False)]
    edge=next(e for e in artifact_edges('/work/a',rows,'AMBIT',{},[]) if e['read']=='3')
    assert edge['write']=='1'


def test_step_origin_and_v4_independence():
    base=dict(host='node',boot='b',uid=2,cgroup=5,capture_job='4',exec_source_clean=True,evidence={'ordinal':3})
    fork=dict(base,operation='fork',pid=8,creator_uid=0,creator_pid=1,creator_comm='slurmstepd',at=1)
    script=dict(base,operation='process_exec',pid=8,old_pid=8,filename='/var/spool/slurmd/job4/slurm_script',at=2)
    child=dict(fork,pid=9,creator_pid=8,creator_uid=2,creator_comm='bash',at=3)
    event=dict(script,pid=9,old_pid=9,filename='/usr/bin/srun',at=4)
    rows=[fork,script,child,event]
    snap=dict(host='node',boot='b',at=6,end=7,creator=('node',9),ref='scheduler')
    assert batch_step_origin('4',[snap],rows)
    assert not batch_step_origin('7',[snap],rows)
    assert not batch_step_origin('4',[snap],rows+[dict(event,operation='exit',at=5)])
    assert not batch_step_origin('4',[snap],[dict(fork,creator_comm='sshd'),*rows[1:]])
    assert not batch_step_origin('4',[],rows)
    assert view_candidates('V4','4.1',{'4':{'v4-call'}},True)=={'v4-call'}
    assert not view_candidates('V4','4.1',{'4':{'v4-call'}},False)


def test_overlapping_opens_and_same_job_are_not_continuations():
    rows=[dict(op(1,'1',2,True),returned_at=9),op(2,'2',5,True),op(3,'3',10,False)]
    edge=next(e for e in artifact_edges('/work/a',rows,'AMBIT',{},[]) if e['read']=='3')
    assert edge['producer'] is None
    local=dict(edge,producer=['3','c'],consumer=['3','c'])
    assert not continuation_routes([local],{'3':'a'})


def test_single_host_pid_does_not_override_conflicting_snapshots():
    a=dict(host='node',boot='b',at=5,end=7,creator=('node',9),ref='a')
    assert not batch_step_origin('4',[a,dict(a,creator=('node',10))],[])


def test_step_binding_survives_failure_before_worker_exec():
    from report_metrics import step_call
    binding = dict(edge='step', job='12', step='0', status='unique', calls=['launch'],
                   environment={'status':'missing-job-environment'})
    assert step_call([binding], '12.0') == 'launch'
    assert step_call([dict(binding, edge='allocation')], '12.0') is None
    assert step_call([binding, dict(binding, status='ambiguous')], '12.0') is None
    assert step_call([binding], '12.1') is None


def test_direct_allocation_requires_consistent_independent_sources():
    from report_metrics import direct_allocation_witnesses
    jobs={'12':'srun -n 8 lmp'}
    snapshots={'12':[dict(host='login',sid=100,record={'file':'snap'})]}
    g=dict(host='login',boot='b',pid=100,sid=100,filename='/usr/bin/srun',
           argv=['/usr/bin/srun','-n','8','lmp'],complete=True,truncated=False,id='native/42')
    p=dict(host='login',boot='b',pid=100,filename='/usr/bin/srun',evidence={'ordinal':10})
    def witness(gs, args=jobs):
        return direct_allocation_witnesses(args,snapshots,gs,{'call':[p]})
    assert witness([g])['12'][0]=='call'
    assert not witness([g,dict(g,pid=200)])
    assert not witness([dict(g,complete=False)])
    assert not witness([dict(g,argv=None)])
    assert not witness([g],{'12':'srun -n 9 lmp'})
    assert not witness([dict(g,sid=101)])

@pytest.mark.parametrize('view',['AMBIT','V4'])
def test_scheduler_orders_cross_node_artifact_only_for_unique_writer(view):
    w=op(1,'1',10000,True); r=op(2,'2',4,False,host='node2')
    owners={'1':'call1','2':'call2'}
    def read(rows, end='2026-12-15T12:50:00'):
        windows={'1':{'end':end},'2':{'start':'2026-12-15T12:51:00'}}
        return next(e for e in artifact_edges('/work/a',rows,view,owners,[],windows) if e['read']=='2')
    assert read([w,r])['producer']==['1','call1']
    assert read([w,r],end='2026-12-15T12:51:00')['producer'] is None
    assert read([w,r,dict(w,id='3')])['producer'] is None
    if view=='AMBIT':
        assert read([dict(w,nfs_identity=None),r])['producer'] is None
