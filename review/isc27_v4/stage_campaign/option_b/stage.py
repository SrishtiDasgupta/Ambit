"""Publish a fresh project from an operator-owned input store. Never copy a directory."""
import argparse
from datetime import date
import hashlib
import json
from pathlib import Path
import tempfile

HERE = Path(__file__).resolve().parent


def stage(flow: str, inputs: Path, pins: dict, destination: Path, *, cohort: str = 'plain') -> None:
    if cohort not in ('plain', 'variant'):
        raise ValueError('Unknown cohort')
    files = {
        'noaa': [f'oisst-avhrr-v02r01.{date(2023, 5, i):%Y%m%d}.nc' for i in range(1, 9)],
        'gr4j': ['current.dly'],
        'lammps': ['trajectory.in'],
    }[flow]
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        project = Path(tmp)/'project'
        (project/'inputs').mkdir(parents=True)
        for name in files:
            source = (HERE/flow if flow == 'lammps' else inputs)/name
            payload = source.read_bytes()
            if hashlib.sha256(payload).hexdigest() != pins[name]:
                raise ValueError(f'Unexpected scientific input: {name}')
            if flow == 'noaa' and cohort == 'variant' and name in (
                'oisst-avhrr-v02r01.20230503.nc', 'oisst-avhrr-v02r01.20230507.nc'
            ):
                continue
            (project/'inputs'/name).write_bytes(payload)
        (project/'README.md').write_bytes((HERE/flow/'README.md').read_bytes())
        project.rename(destination)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('flow', choices=['noaa', 'gr4j', 'lammps'])
    parser.add_argument('inputs', type=Path)
    parser.add_argument('pins', type=Path)
    parser.add_argument('destination', type=Path)
    args = parser.parse_args()
    stage(args.flow, args.inputs, json.loads(args.pins.read_bytes()), args.destination)
