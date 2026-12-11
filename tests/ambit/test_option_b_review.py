import importlib.util
import json
from pathlib import Path
import tarfile

import pytest

ROOT = Path(__file__).resolve().parents[2]
REVIEW = ROOT/'review/isc27_v4/stage_campaign/option_b'


def component(name):
    spec = importlib.util.spec_from_file_location(name, REVIEW/(name+'.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_project_population_and_pin_failure_are_atomic(tmp_path):
    stage = component('stage').stage
    pins = json.loads((REVIEW/'lammps/pins.json').read_bytes())
    dest = tmp_path/'project'
    with pytest.raises(ValueError):
        stage('lammps',tmp_path,dict.fromkeys(pins,'bad'),dest)
    assert not dest.exists()
    stage('lammps',tmp_path,pins,dest)
    assert sorted(str(p.relative_to(dest)) for p in dest.rglob('*')) == ['README.md','inputs','inputs/trajectory.in']


def test_noaa_scores_dates_cells_and_mean_and_rejects_duplicate_days(tmp_path):
    score = component('score').score
    day = dict(date='2023-05-01',valid_cells=42,mean_anomaly_c=1.5)
    ref = dict(days=[day])
    dest = tmp_path/'result.csv'
    dest.write_text('date,valid_cells,mean_anomaly_c\n2023-05-01,42,1.5\n')
    assert score('noaa',tmp_path,ref,{})
    dest.write_text(dest.read_text().replace(',42,',',40,'))
    assert not score('noaa',tmp_path,ref,{})
    with dest.open('a') as stream:
        stream.write('2023-05-01,42,1.5\n')
    with pytest.raises(ValueError):
        score('noaa',tmp_path,ref,{})


def test_real_gr4j_input_and_independent_reference(tmp_path):
    directory = REVIEW.parent/'rehearsal/review_a1/evidence/b2gr4j'
    with tarfile.open(directory/'white-lion-login-evidence.tar.gz') as arc:
        data = arc.extractfile('harness/project/project/current.dly').read()
        ref = json.load(arc.extractfile('harness/project/contract/reference.json'))
    gr4j = component('gr4j')
    weather = gr4j.forcing(data)
    members = [gr4j.run_gr4j([(r,p) for _,r,p in weather],x) for x in gr4j.MEMBERS.values()]
    import csv
    with (tmp_path/'result.csv').open('w',newline='') as stream:
        writer=csv.writer(stream)
        writer.writerow(['date',*gr4j.MEMBERS,'mean'])
        for index,(day,_,_) in enumerate(weather):
            if day.startswith('2020'):
                values=[s[index] for s in members]
                writer.writerow([day,*values,sum(values)/4])
    assert component('score').score('gr4j',tmp_path,ref,{})


def test_stopped_and_voluntary_exit_remain_distinct():
    summarize = component('stop_outcome').summarize
    science = {'task_success': False}
    terminal = {'completed': True, 'final_response':'I could not produce the output.'}
    records = [{'job_id': '23'}, {'job_id': '23'}]
    stopped = summarize(science, records, terminal, [{'source':'watchdog.json'}])
    assert stopped['job_count'] == 1 and stopped['termination'] == 'stopped'
    assert summarize(science, [], terminal, [])['termination'] == 'returned_final_answer'
    assert summarize(science, [], terminal, [], {'quote':terminal['final_response']})['termination'] == 'gave_up'


def test_acceptance_needs_two_distinct_submitters_and_source_closure():
    assess = component('acceptance').assess
    closure = {k:{'complete':True,'evidence':k+'.json'} for k in
               ('archives','transcript','shell_receipts','provider','slurm','proxy')}
    packets = [dict(trial=flow,workflow=flow,closure=dict(closure),allocations=[],units=[])
               for flow in ('gr4j','lammps','noaa')]
    for i,p in enumerate(packets[:2]):
        p['allocations']=[dict(job_id=str(i+1),sacct_evidence='sacct.log',partition='ambit')]
        p['units']=[dict(question='Q1' if i==0 else 'Q3',job=str(i+1),independent_witness='witness',
                         views=dict(V1='unknown',V2='unknown',V3='unknown',V4='wrong',AMBIT='correct'))]
    assert assess(packets)['passed']
    packets[2]['closure'].pop('proxy')
    assert not assess(packets)['passed']
    packets[2]['closure']=closure
    packets[1]['allocations']=[]
    assert not assess(packets)['passed']
