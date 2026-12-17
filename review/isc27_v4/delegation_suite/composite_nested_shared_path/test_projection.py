from pathlib import Path
from projection import prediction


def fixture():
    identity = ['server', 2049, 'fs1', 36, 'a'*64]
    def event(job, path, write, call):
        return dict(operation='open',success=True,job=job,capture_job=job,tree={'verified':True},
                    call=call,write=write,read=not write,host_path=path,nfs_identity=identity.copy(),
                    evidence={'ordinal':int(job)},nfs_evidence=[{'member':'nfs-handles.bin'}])
    return dict(rows=[],operations=[event('2','/p/.tmp',True,'A'),event('4','/p/msd.dat',False,'C')],
                jobs=[dict(job='2',end='2026-01-01T10:00:00'),dict(job='4',start='2026-01-01T10:00:02')])


def ask(data,unit='producer_consumer_pair',view='AMBIT'):
    return prediction(view,'case/'+unit,dict(subject=['2','4'],read_path='/p/msd.dat'),data,Path('/p'))


def test_rename_and_call():
    data=fixture()
    assert ask(data)['value']==['2','4']
    assert ask(data,'producer_call')['value']=='A'
    assert 'value' not in ask(data,view='V4')


def test_conflicting_domain_or_second_writer():
    data=fixture()
    data['operations'][0]['nfs_identity'][2]='fs2'
    assert 'value' not in ask(data)
    data=fixture()
    data['operations'].append(dict(data['operations'][0],job='3',capture_job='3',call='B'))
    assert 'value' not in ask(data)


def test_missing_identity_or_order():
    data=fixture()
    data['operations'][1]['nfs_identity']=None
    assert 'value' not in ask(data)
    data=fixture()
    data['jobs'][0]['end']=data['jobs'][1]['start']
    assert 'value' not in ask(data)
