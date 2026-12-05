"""Size genuine scientific work using independent, OFF-only calibration jobs."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile

from .isc_e2_prediction import HEADROOM, predict
from .isc_e_headroom_review import P3B
from .isc_e_writer_review import load, save

WORK = Path('temp/isc-e2')
DEST = Path('review/isc27_v4/stage_e/e2_overhead')
CASES = {'noaa': ('pilot-noaa-01', 1000), 'lammps': ('pilot-lammps-02', 10),
         'gr4j': ('pilot-gr4j-01', 10)}


def seconds(pilot: dict) -> float:
    if pilot.get('error') or not pilot.get('science', {}).get('passed'):
        raise ValueError('sizing requires an independent scientific pass')
    value = pilot['science']['body_ns'] / 1e9
    if value <= 0:
        raise ValueError('missing worker time')
    return value


def qualified(pilot: dict) -> bool:
    return bool(pilot.get('science', {}).get('passed') and 180 <= seconds(pilot) <= 300)


def interpolate(first: dict, second: dict, quantum: int) -> int:
    delta_time = seconds(second) - seconds(first)
    delta_units = second['units'] - first['units']
    if not delta_units or not delta_time or delta_units / delta_time <= 0:
        raise ValueError('calibration has no positive slope')
    units = second['units'] + (240 - seconds(second)) * delta_units / delta_time
    return max(quantum, round(units / quantum) * quantum)


def dispatch(slot: str, route: str, units: int) -> None:
    args = dict(e2_action='job', package_id='c03', route=route, slot=slot, units=units)
    with (WORK / (slot + '.log')).open('xb') as log:
        subprocess.run(['./deploy/ansible/run_white_lion_ansible.sh', 'deploy/ansible/isc_e2_workload.yml',
                        '-e', json.dumps(args)], stdout=log, stderr=subprocess.STDOUT,
                       env=dict(os.environ, AMBIT_ANSIBLE_LIMIT='white-lion-login'), check=True)
    row = load(WORK / (slot + '.json'))
    print(route, units, row.get('job'), row.get('science', row.get('error')), flush=True)


def history(route: str) -> list[dict]:
    first = load(WORK / (CASES[route][0] + '.json'))
    subsequent = sorted(WORK.glob('pilot-confirm-' + route + '*.json'),
                        key=lambda p: (len(p.stem), p.stem))
    return [first] + [load(p) for p in subsequent if '.' not in p.stem]


def freeze() -> None:
    if (DEST/'frozen-work.json').exists():
        raise FileExistsError('workload already frozen')
    chosen = {route: history(route)[-1] for route in CASES}
    if not all(qualified(p) for p in chosen.values()):
        raise ValueError('a fixed workload has not passed independent 180–300 second confirmation')
    if list(WORK.glob('arm-*')):
        raise ValueError('cannot freeze sizing after a measured slot has begun')
    raw = DEST / 'sizing'
    raw.mkdir(exist_ok=True)
    package = WORK/'workload-c03.tar.gz'
    def sha(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()
    with tarfile.open(package) as archive:
        for name,output in [('members.sha256','workload-members.sha256.json'),('spec.json','workload-spec.json')]:
            (raw/output).write_bytes(archive.extractfile(name).read()+b'\n')
    sizes = {r: p['units'] for r, p in chosen.items()}
    predictions = predict(load(HEADROOM), load(P3B), sizes['lammps'])
    record = dict(package_sha256=sha(package), units=sizes, chosen={r:p['slot'] for r,p in chosen.items()},
                  package_id='c03', body_seconds={r:seconds(p) for r,p in chosen.items()},
                  predictions=predictions, preregistration_sha256=sha(DEST/'prediction.md'), pilots={})
    for path in sorted(WORK.glob('pilot-*.json')):
        if '.' in path.stem:
            continue
        row = load(path)
        if 'route' in row and 'slot' in row:
            shutil.copyfile(path, raw / path.name)
            record['pilots'][row['slot']] = sha(path)
    lines = ['# Frozen E2 scientific workloads', '',
             'These OFF calibration jobs ran before the measured schedule with the original Slurm hooks. '
             'The scientific verdict comes from the independent checker. Elapsed time is the slowest '
             'worker body for NOAA and GR4J and the extended integration loop for LAMMPS.', '',
             '| Route | Calibration job | Work per rank or simulation | Application seconds | DEFAULT, extra s | FULL, extra s |',
             '|---|---:|---|---:|---:|---:|']
    labels = {'noaa':'spatial means per rank', 'lammps':'additional integration steps',
              'gr4j':'four-member parameter groups'}
    for route, row in chosen.items():
        modes = predictions[route.upper()]
        lines.append(f"| {route.upper()} | {row['job']} | {sizes[route]:,} {labels[route]} | "
                     f"{seconds(row):.3f} | {modes['default']['expected_extra_seconds']:.6f} | "
                     f"{modes['full']['expected_extra_seconds']:.6f} |")
    lines += ['', 'The final predictions apply the previously published equation and prices. '
              'The 240-second denominator in the prediction JSON is the pre-registered reference. '
              'Every calibration attempt, including the first failed LAMMPS staging attempt and out-of-range durations, '
              'is retained in sizing/. Each scientific arm uses this package and its fixed amount of work.']
    save(DEST/'frozen-work.json', record)
    (DEST/'sizing.md').write_text('\n'.join(lines)+'\n')


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('action', choices=['initial', 'refine', 'freeze'], default='initial', nargs='?')
    cli.add_argument('route', choices=list(CASES), nargs='?')
    args = cli.parse_args()
    if args.action == 'freeze':
        freeze()
    else:
        for route in [args.route] if args.route else CASES:
            cases = history(route)
            quantum = CASES[route][1]
            if args.action == 'initial':
                units = max(quantum, round(240 * cases[0]['units'] / seconds(cases[0]) / quantum) * quantum)
                dispatch('pilot-confirm-' + route, route, units)
            elif not qualified(cases[-1]):
                units = interpolate(cases[-2], cases[-1], quantum)
                dispatch(f'pilot-confirm-{route}-{len(cases):02d}', route, units)
