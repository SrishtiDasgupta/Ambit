"""Offline scorer. Inputs are sealed operator copies, outside the agent's namespace."""
import argparse
import csv
from dataclasses import replace
from datetime import date
import hashlib
import json
import math
import os
from pathlib import Path
import stat

from src.ambit.ensemble_science import check
from src.ambit.isc_noaa_oisst_workflow import ABS_TOLERANCE_C
from src.ambit.lammps_task_oracle import LammpsTaskSpecification, evaluate_lammps_task


def csv_rows(directory: Path, fields: list[str]) -> dict:
    with (directory/'result.csv').open(newline='', encoding='utf-8') as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != fields:
            raise ValueError('CSV header differs from the assignment')
        days = {}
        for row in reader:
            day = row.pop('date')
            if day in days or date.fromisoformat(day).isoformat() != day or None in row:
                raise ValueError('Duplicate date or malformed row')
            days[day] = {key: (int(value) if key == 'valid_cells' else float(value)) for key,value in row.items()}
            if not all(math.isfinite(x) for x in days[day].values()):
                raise ValueError('Non-finite scientific result')
        return days


def score(flow: str, snapshot: Path, reference: dict, account: dict) -> bool:
    if flow == 'noaa':
        rows = csv_rows(snapshot, ['date', 'valid_cells', 'mean_anomaly_c'])
        truth = {row['date']: row for row in reference['days']}
        return bool(truth and rows.keys() == truth.keys() and all(
            row['valid_cells'] == truth[d]['valid_cells'] and
            abs(row['mean_anomaly_c']-truth[d]['mean_anomaly_c']) <= ABS_TOLERANCE_C for d,row in rows.items()))
    if flow == 'gr4j':
        members = ['m1','m2','m3','m4']
        rows = csv_rows(snapshot, ['date', *members, 'mean'])
        series = [(m, {d:r[m] for d,r in rows.items()}) for m in members]
        return check(reference['series'], series, {d:r['mean'] for d,r in rows.items()})['passed']
    source = (Path(__file__).parent/'lammps/trajectory.in').read_bytes()
    spec = replace(LammpsTaskSpecification(**reference), input_sha256=hashlib.sha256(source).hexdigest())
    result = evaluate_lammps_task(specification=spec, input_payload=source,
        log_payload=(snapshot/'log.lammps').read_bytes(), final_data_payload=(snapshot/'final.data').read_bytes(),
        restart_payload=(snapshot/'final.restart').read_bytes(), restart_validation_log_payload=(snapshot/'restart.log').read_bytes(),
        restart_validation_returncode=account['restart_validation_returncode'], execution_returncode=account['execution_returncode'],
        restart_validation_stderr_payload=(snapshot/'restart.stderr').read_bytes(), launcher_stderr_payload=(snapshot/'launcher.stderr').read_bytes())
    return result.disposition.value == 'passed'


def private_tree(path: Path) -> None:
    for parent in (path, *path.parents):
        mode = parent.lstat()
        if mode.st_uid or mode.st_mode & 0o022 or not stat.S_ISDIR(mode.st_mode):
            raise ValueError('Scorer requires operator-controlled path components')
    if path.stat().st_mode & 0o077:
        raise ValueError('Scorer input directory must be root-only')
    for item in path.iterdir():
        mode = item.lstat()
        if mode.st_uid or mode.st_mode & 0o022 or not stat.S_ISREG(mode.st_mode) or mode.st_nlink != 1:
            raise ValueError('Unsafe scorer snapshot member')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('flow', choices=['noaa','gr4j','lammps'])
    parser.add_argument('snapshot', type=Path)
    parser.add_argument('private_reference', type=Path)
    args = parser.parse_args()
    if os.getuid() != 0:
        raise PermissionError('Operator scorer only')
    for path in (args.snapshot,args.private_reference):
        private_tree(path.absolute())
    ref = json.loads((args.private_reference/'reference.json').read_bytes())
    trial = json.loads((args.snapshot/'accounting.json').read_bytes())
    try:
        passed = score(args.flow,args.snapshot,ref,trial)
        reason = None if passed else 'scientific comparison failed'
    except (FileNotFoundError, UnicodeError, ValueError, TypeError) as error:
        passed, reason = False, str(error)
    print(json.dumps(dict(task_success=passed, scientific_result='pass' if passed else 'fail', reason=reason)))
