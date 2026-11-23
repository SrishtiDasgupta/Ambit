"""Apply the corrected corner residual to the sealed Re=400 calibration fields."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory
from time import monotonic

from src.ambit.cavity_qualification import first_pair, verify


CHECKER = Path('src/ambit/cavity_qualification.py')
REFERENCE = Path('deploy/ansible/files/cavity_ghia_re400_v01.csv')


def pin(data: bytes) -> str:
    return sha256(data).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    fixed = (args.run / 'fixed-execution.json').read_bytes()
    manifest = (args.run / 'scientific-artifacts.json').read_bytes()
    raw = json.loads(json.loads(fixed)['stdout'])
    exported = json.loads(manifest)
    archive = args.run / 'scientific-artifacts.tar.gz'
    if pin(archive.read_bytes()) != exported['sha256'] or pin(REFERENCE.read_bytes()) != raw['plan']['source_pins']['reference.csv']:
        raise ValueError('scientific archive or numerical reference digest disagrees with its receipt')

    cases = []
    verdicts = []
    with tarfile.open(archive, 'r:gz') as fields:
        for attempt in raw['cases']:
            if attempt['route'] == 'preflight':
                continue
            grid = attempt['grid']
            row = dict(case=attempt['case'], grid=grid, job_id=attempt['job_id'])
            cases.append(row)
            verdicts.append(dict(grid=grid, converged=False, accurate=False))
            if not attempt.get('mounts_verified') or not attempt.get('shared_memory_verified') or (
                    attempt.get('failure') not in (None, 'independent residual differs from the solver residual')):
                row['failure'] = attempt.get('failure') or 'worker environment was not verified'
                continue
            with TemporaryDirectory(prefix='ambit-cavity-verify-') as temp:
                work = Path(temp)
                for filename in ('solution.petsc', 'initial.petsc', 'solver.json'):
                    member = f"{attempt['case']}/work/{filename}"
                    with fields.extractfile(member) as source:
                        data = source.read()
                    if pin(data) != exported['files'][member]:
                        raise ValueError(f'archived field digest disagrees for {member}')
                    (work / filename).write_bytes(data)
                started = monotonic()
                try:
                    row['verdict'] = verify(work, REFERENCE, attempt['job_id'], grid, None, None)
                    verdicts[-1] = row['verdict']
                except ValueError as error:
                    row['failure'] = str(error)
                row['validation_seconds'] = monotonic() - started

    output = dict(fixed_receipt_sha256=pin(fixed), scientific_manifest_sha256=pin(manifest),
                  scientific_archive_sha256=exported['sha256'], reference_sha256=pin(REFERENCE.read_bytes()),
                  original_checker_sha256=raw['plan']['source_pins']['checker.py'], checker_sha256=pin(CHECKER.read_bytes()),
                  pair=first_pair(verdicts), cases=cases)
    output_path = args.output or args.run / 'screen-validation-v02.json'
    with output_path.open('x') as stream:
        json.dump(output, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write('\n')


if __name__ == '__main__':
    main()
