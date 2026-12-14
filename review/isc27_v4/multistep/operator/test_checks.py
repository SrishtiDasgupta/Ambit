import csv
from pathlib import Path
import sys
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parent))
from check import check


def write(folder, name, rows):
    with (folder/name).open('w',newline='') as stream:
        csv.writer(stream).writerows(rows)


@pytest.mark.parametrize('bad',[['2023-02',27,0.5], ['2023-02',28,'nan'],['2023-02',28,0.7]])
def test_wrong_day_count_nonfinite_and_wrong_mean(tmp_path,bad):
    header=['month','days','mean_anomaly_c']
    expected={'monthly.csv':[['2023-02',28,0.5]]}
    write(tmp_path,'monthly.csv',[header,*expected['monthly.csv']])
    check('noaa',tmp_path,expected)
    write(tmp_path,'monthly.csv',[header,bad])
    with pytest.raises(ValueError): check('noaa',tmp_path,expected)


def test_wrong_region_and_duplicate_date(tmp_path):
    header=['date','runoff_mm']
    expected={'regional.csv':[['2020-02-29',1.125]]}
    for rows in ([['2020-02-29',1.0]],expected['regional.csv']*2):
        write(tmp_path,'regional.csv',[header,*rows])
        with pytest.raises(ValueError): check('gr4j',tmp_path,expected)


def test_lammps_excludes_equilibration_sample_and_requires_restart_probe(tmp_path):
    samples={str(s): [2.0,-6.0] for s in range(1000,3001,100)}
    samples['1000']=[1.0,-5.0]
    write(tmp_path,'production.csv',[['step','temperature','potential_energy_per_atom'],
                                     *[[s,*v] for s,v in samples.items()]])
    summary=['samples','mean_temperature','mean_potential_energy_per_atom']
    write(tmp_path,'summary.csv',[summary,[20,2,-6]])
    equilibrium=dict(temperature=1,potential_energy_per_atom=-5)
    ref=dict(equilibrium=equilibrium,candidate_probe=dict(step=1000,atoms=500000,**equilibrium),
             restart_replay=samples)
    check('lammps',tmp_path,ref)
    ref['candidate_probe']['step']=900
    with pytest.raises(ValueError): check('lammps',tmp_path,ref)
    ref['candidate_probe']['step']=1000
    write(tmp_path,'summary.csv',[summary,[21,41/21,-125/21]])
    with pytest.raises(ValueError): check('lammps',tmp_path,ref)


def test_assignments_and_declared_inputs_are_separate_from_staging():
    import json
    from contracts import assignments, declared_inputs
    base=Path(__file__).resolve().parents[1]
    result=assignments(json.loads((base/'schedule.json').read_bytes()))
    assert len(result)==9 and all(entry['population']=='multi-step' for entry in result.values())
    for flow,n in [('gr4j',5),('lammps',1),('noaa',59)]:
        path=base/'public'/flow
        rows=list(csv.DictReader((path/'inputs/catchments.csv').open())) if flow=='gr4j' else None
        routes=declared_inputs(flow,(path/'README.md').read_text(),'/project',rows)
        assert len(routes)==n
        if flow=='noaa':
            assert set(routes['2023-02-11'].values())=={'project','archive'}
