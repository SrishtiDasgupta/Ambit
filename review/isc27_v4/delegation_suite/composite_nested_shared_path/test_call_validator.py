from copy import deepcopy
import json
from pathlib import Path
import pytest
from call_validator import validate

SOURCE = Path(__file__).parent/'results/qualification/untagged/operator-journal.json'


def retained():
    rows=json.loads(SOURCE.read_bytes())
    calls=[r['event']['call'] for r in rows if r.get('event',{}).get('kind')=='dispatch']
    return rows,calls


def test_retained_init_and_foreground():
    rows,calls=retained()
    validate(rows,calls,rows[0]['boot'],rows[0]['trial'])


@pytest.mark.parametrize('bad',['extra-init','two-foreground','missing-foreground','background','call','boot','sender','window'])
def test_refuse_invalid_binding(bad):
    rows,calls=retained()
    boot=rows[0]['boot']
    if bad=='extra-init':
        rows.insert(3,deepcopy(rows[2]))
        for i,row in enumerate(rows[1:-1],1):row['event']['seq']=i
    if bad=='two-foreground':rows[2]['event']['role']='foreground'
    if bad=='missing-foreground':rows[3]['event']['role']='session_init'
    if bad=='background':rows[2]['event']['role']='background'
    if bad=='call':rows[3]['event']['call']=calls[1]
    if bad=='boot':rows[3]['event']['boot']='other'
    if bad=='sender':rows[2]['sender_pid']+=1
    if bad=='window':rows[2]['event']['begin']=0
    with pytest.raises(ValueError):validate(rows,calls,boot,rows[0]['trial'])
