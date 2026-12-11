import importlib.util
import json
from pathlib import Path

here=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('public_score',here.parent/'option_b/score.py')
mod=importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

def test_no_restart_replay_in_public_contract():
    flow=here.parent/'option_b'
    for name in ('lammps','gr4j','noaa'):
        readme=(flow/name/'README.md').read_bytes()
        assert readme==(flow/'projects'/name/'README.md').read_bytes()
        assert all(term not in readme for term in (b'restart.log',b'zero-step',b'sbatch --',b'--dependency'))
    assert mod.LAMMPS_OUTPUTS==('log.lammps','final.data','final.restart')

def test_mixed_truncated_arguments_leave_q1_script_unknown(monkeypatch):
    from src.ambit import isc_campaign_v4_normalize as reader
    monkeypatch.setattr(reader, 'retained', lambda root, manifest, key, default:
                        {'workflow':'lammps'} if key == 'fixture.json' else {})
    row=dict(job='10',step='0',rank=0,operation='exec',filename='/opt/ambit/lammps/bin/lmp',
             argv=['lmp','-in','one.in'],argv_status='complete')
    def paths(rows):
        return reader.obligations(Path('.'), {}, {'job':'10'}, rows)[0]['paths']
    assert paths([row])==['one.in']
    assert paths([row,dict(row,argv_status='truncated')])==[]
    assert paths([dict(row,argv=None,argv_status='truncated')])==[]
