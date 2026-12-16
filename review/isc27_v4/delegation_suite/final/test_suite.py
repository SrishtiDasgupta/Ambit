import pytest
from suite import scope, verdict, tag_answer, pending_submission

def test_units():
    rows=scope()
    assert len(rows)==21 and len({r['pattern'] for r in rows})==18
    assert {r['pattern'] for r in rows if 'host/time' in r['views']}=={'colocated_jobs'}
    assert all({'V1','V2','V3','V4','AMBIT'}<=set(r['views']) for r in rows)

def test_absences():
    assert verdict(None,{'value':None})=='missing truth'
    assert verdict({'value':None},None)=='unknown'
    assert verdict({'value':None},{'value':None})=='correct'
    assert verdict({'value':[]},{'value':None})=='wrong'

def test_tag_isolation():
    fields={'subject':'42','token':'tok','level':'allocation'}
    assert tag_answer('V5-env','42','allocation',[fields],{'tok':'A'})=={'value':'A'}
    assert tag_answer('V5-comment','42','step',[fields],{'tok':'A'}) is None
    with pytest.raises(ValueError):
        tag_answer('V5-env','42','allocation',[dict(fields,truth='A')],{'tok':'A'})
    assert tag_answer('V5-env','42','allocation',[fields,dict(fields,token='other')],{'tok':'A','other':'B'}) is None

def test_pending():
    assert pending_submission('srun: job 13 queued and waiting for resources',['13|CANCELLED|None|None assigned'])=='13'
    with pytest.raises(ValueError):
        pending_submission('srun: job 13 queued and waiting for resources',['13|CANCELLED|None|None assigned','13.0|FAILED|time|node1'])
