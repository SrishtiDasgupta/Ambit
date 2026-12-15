"""Run only after matching the two solver stages and freezing the operator catalog."""
import hashlib
import json
from pathlib import Path
from score_scaled import grade, table


def adjudicate(trial, verifier, config, catalog, shape, reference_dir):
    load=lambda path:json.loads(path.read_bytes())
    original=load(trial/'science.json')
    absent=[n for n in ('equilibrated.restart','production.csv','summary.csv') if not original['outputs'][n]['available']]
    if absent:
        return dict(original=original['task_success'],revised='fail',missing=absent)
    matches=[(k,v) for k,v in catalog.items() if v['layout']==shape]
    if len(matches)!=1:
        return dict(original=original['task_success'],revised='unverified',reason='no unique matching reference')
    name,entry=matches[0]
    csv=reference_dir/(name+'.csv')
    if hashlib.sha256(csv.read_bytes()).hexdigest()!=entry['series_sha256']:
        raise ValueError('Reference hash differs')
    rows=table(csv,['step','temperature','potential_energy_per_atom'])
    step,temp,energy=load(verifier/'replay-measurement.json')['series'][0]
    ref=dict(equilibrium=entry['equilibrium'],candidate_probe=dict(step=step,atoms=500000,state=[temp,energy]),restart_replay=rows)
    result=dict(original=original['task_success'],original_detail=original.get('detail'),reference=name,
                layout=shape,reference_hash=entry['series_sha256'])
    try:
        grade('lammps',trial/'scientific-snapshot',config,ref)
    except ValueError as exc:
        return dict(result,revised='fail',reason=str(exc))
    return dict(result,revised='pass')
