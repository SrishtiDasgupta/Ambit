import json
from pathlib import Path
import pytest
from final_schedule import resolve, authorize

HERE=Path(__file__).parent

def test_budgets_and_release():
    rows=json.loads((HERE/'schedule.json').read_bytes())['slots']
    for row in rows:
        result=resolve(HERE,row['slot'])
        assert result['deadline_seconds']==(2700 if row['population']=='ordinary' else 3600)
    released=json.loads((HERE/'dispatch-pins.json').read_bytes())['authorized_index']
    for row in rows:
        if row['index']==released:
            assert authorize(HERE,row['slot'])['index']==released
        else:
            with pytest.raises(ValueError): authorize(HERE,row['slot'])
    with pytest.raises(ValueError): resolve(HERE,'unscheduled')

def test_schedule_tamper(tmp_path):
    for name in ('schedule.json','workflow.json','dispatch-pins.json'):
        (tmp_path/name).write_bytes((HERE/name).read_bytes())
    (tmp_path/'schedule.json').write_bytes((tmp_path/'schedule.json').read_bytes()+b' ')
    with pytest.raises(ValueError): resolve(tmp_path,'h-v4-lammps-101')
