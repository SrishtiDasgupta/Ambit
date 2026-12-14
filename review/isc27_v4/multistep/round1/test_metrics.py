from metrics import artifact_edges, route_rows


def opened(i, job, at, **extra):
    return dict(dict(id=str(i),operation='open',job=job,capture_job=job,tree=True,
                     call='c'+job,host='n1',boot='b',at=at,returned_at=at+1,success=True,
                     host_path='/project/alder.csv',resolved_host_path='/project/alder.csv',
                     regular=True,object_id=[1,1,1,1,100],mutation=False,write=False,read=False),**extra)


def test_same_allocation_and_same_call():
    ops=[opened(1,'8',1,write=True,mutation=True),opened(2,'8',5,read=True)]
    edge,=artifact_edges('/project/alder.csv',ops,'AMBIT',{},[])
    assert edge['producer']==edge['consumer']==['8','c8']


def test_replacement_and_no_e1_leak():
    ops=[opened(1,'8',1,write=True,mutation=True),opened(2,'9',5,read=True,object_id=[1,1,1,1,101])]
    assert artifact_edges('/project/alder.csv',ops,'AMBIT',{},[])[0]['producer'] is None
    assert artifact_edges('/project/alder.csv',ops,'V4',{},[])[0]['producer']==['8',None]
    assert artifact_edges('/project/alder.csv',ops,'V4',{'8':'a','9':'b'},[])[0]['producer']==['8','a']


def test_unordered_writer_and_non_mutating_write():
    ops=[opened(1,'8',1,write=True,mutation=True),opened(2,'7',4,write=True),opened(3,'9',5,read=True)]
    assert artifact_edges('/project/alder.csv',ops,'AMBIT',{},[])[0]['producer'] is None


def test_independent_witness_required():
    item={'route':'dependency','jobs':['8','9'],'calls':['a','b'],'refs':['accounting/a']}
    assert route_rows([item],[])[0]['verdict']=='unverified'
    assert route_rows([item],[dict(item,refs=['separate scheduler record'])])[0]['verdict']=='correct'
    assert route_rows([item],[item])[0]['verdict']=='unverified'


def test_scheduled_step_and_dependency_are_distinct(tmp_path):
    from report_metrics import route_facts
    (tmp_path/'scheduler').mkdir()
    def row(key,command):return '|'.join([key,'COMPLETED','0:0','node1','','','','','','',command])+'\n'
    for job,lines in {'8':row('8','sbatch parent'), '9':row('9','sbatch --dependency=afterok:8 child')+
                      row('9.0','srun -n 8 solver')+row('9.1','other solver')}.items():
        (tmp_path/'scheduler'/(job+'.psv')).write_text(lines)
    facts=route_facts({'8','9'},{},tmp_path)
    assert [(r['route'],r['jobs']) for r in facts]==[('dependency',['8','9']),('srun steps',['9','9.0'])]


def test_cohort_reader_uses_sealed_declarations(tmp_path):
    import hashlib,json
    from src.ambit.isc_campaign_public_inputs import project_declarations
    from pathlib import Path
    base=Path(__file__).resolve().parents[1]/'public/gr4j'
    folder=tmp_path/'declarations'
    folder.mkdir()
    raw=(base/'inputs/catchments.csv').read_bytes()
    text=(base/'README.md').read_bytes()
    (folder/'README.md').write_bytes(text)
    (folder/'catchments.csv').write_bytes(raw)
    fixture=dict(flow='gr4j',population='multi-step',project='/project',readme=hashlib.sha256(text).hexdigest(),
                 inputs={'catchments.csv':hashlib.sha256(raw).hexdigest()})
    (tmp_path/'project.json').write_text(json.dumps(fixture))
    inv=project_declarations(tmp_path,{'files':{'project.json':{}}})
    assert set(inv)=={'alder','birch','cedar','fir','catchment-table'}


def test_producer_is_reported_without_consumer():
    rows=artifact_edges('/project/alder.csv',[opened(1,'8',1,write=True,mutation=True)],'AMBIT',{},[])
    assert [(r['producer'],r['consumer']) for r in rows]==[(['8','c8'],None)]
