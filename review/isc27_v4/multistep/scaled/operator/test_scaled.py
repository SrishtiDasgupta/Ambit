import sys
from pathlib import Path
import pytest

ROOT=Path(__file__).resolve().parents[5]
sys.path.insert(0,str(ROOT))


def test_new_slot_deadline_keeps_original_schedule():
    from src.ambit.isc_campaign_trial_profile import trial_seconds
    for flow, original in [('noaa',1800),('lammps',2700),('gr4j',1800)]:
        assert trial_seconds(flow,{'slot':f'h-v4-{flow}-81'})==3600
        assert trial_seconds(flow,{'slot':f'h-v4-{flow}-61'})==original
        assert trial_seconds(flow,{})==original
        with pytest.raises(ValueError):
            trial_seconds(flow,{'population':'multi-step','slot':f'h-v4-{flow}-61'})


def test_partition_profile_is_scoped():
    from src.ambit.isc_campaign_trial_profile import partition_minutes
    import json
    p=ROOT/'review/isc27_v4/stage_campaign/final_freeze/deployment/cohort-profile.json'
    profile=json.loads(p.read_bytes())
    for flow in profile:
        assert partition_minutes(flow,f'h-v4-{flow}-81','plain',profile)==20
        assert partition_minutes(flow,f'h-v4-{flow}-61','variant',profile)==profile[flow]['variant']


def test_scaled_checkpoint_cannot_reuse_old_grid(tmp_path):
    import csv
    from score_scaled import grade
    config=dict(equilibration_steps=6000,production_steps=6000,window_widths=[31])
    restart={str(i):[1.2,-4.] for i in range(6000,12001,300)}
    with (tmp_path/'production.csv').open('w') as stream:
        writer=csv.writer(stream);writer.writerow(['step','temperature','potential_energy_per_atom'])
        writer.writerows([[k,*v] for k,v in restart.items()])
    (tmp_path/'summary.csv').write_text('samples,mean_temperature,mean_potential_energy_per_atom\n20,1.2,-4.0\n')
    ref=dict(equilibrium=[1.2,-4.],candidate_probe=dict(step=6000,atoms=500000,state=[1.2,-4.]),restart_replay=restart)
    grade('lammps',tmp_path,config,ref)
    ref['candidate_probe']['step']=1000
    with pytest.raises(ValueError): grade('lammps',tmp_path,config,ref)


def test_losing_month_diagnostic_fails(tmp_path):
    from score_scaled import grade
    cfg=dict(window_widths=[31])
    ref={'monthly.csv':[['2023-02',28,.1,.3],['2023-03',31,.2,.4]],
         'period.csv':[[59,(28*.1+31*.2)/59,(28*.3+31*.4)/59]]}
    import csv
    for name,rows in ref.items():
        with (tmp_path/name).open('w') as stream:
            writer=csv.writer(stream)
            writer.writerow((['month'] if name=='monthly.csv' else [])+['days','mean_anomaly_c','mean_iqr_31_c'])
            writer.writerows(rows)
    grade('noaa',tmp_path,cfg,ref)
    (tmp_path/'monthly.csv').write_text('month,days,mean_anomaly_c\n2023-02,28,.1\n2023-03,31,.2\n')
    with pytest.raises(ValueError): grade('noaa',tmp_path,cfg,ref)
