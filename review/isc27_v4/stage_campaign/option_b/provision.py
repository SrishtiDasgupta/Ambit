"""Prepare the public project and retain its assignment and input hashes as root."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import tempfile

from stage import HERE, stage


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def publish(path: Path, value: dict) -> dict:
    """Atomically publish once, including when two operators retry a slot."""
    with tempfile.NamedTemporaryFile(dir=path.parent, mode='w') as stream:
        json.dump(value, stream, sort_keys=True)
        stream.flush()
        os.fsync(stream.fileno())
        try:
            os.link(stream.name, path)
        except FileExistsError:
            pass
    return json.loads(path.read_bytes())


def prepare(trial: Path, flow: str, destination: Path) -> None:
    if os.getuid() or not trial.is_absolute():
        raise PermissionError('Use an absolute root-only trial directory')
    for p in (trial.parent, *trial.parent.parents):
        if p.is_symlink() or p.stat().st_uid or p.stat().st_mode & 0o022:
            raise PermissionError(p)
    trial.mkdir(mode=0o700, exist_ok=True)
    if trial.is_symlink() or trial.stat().st_uid or trial.stat().st_mode & 0o077:
        raise PermissionError(trial)
    assignment = publish(trial/'assignment.json', dict(flow=flow, cohort=secrets.choice(['plain','variant'])))
    if assignment['flow'] != flow:
        raise ValueError('Trial workflow differs from recorded assignment')
    cohort = assignment['cohort']
    pins = json.loads((HERE/flow/'pins.json').read_bytes())
    record = trial/'project.json'
    if destination.exists():
        if not record.is_file() or json.loads(record.read_bytes())['project'] != str(destination):
            raise FileExistsError(destination)
        if destination.stat().st_uid != 0:
            raise PermissionError('Project already handed to the workload UID')
    else:
        stage(flow, HERE/'projects'/flow/'inputs', pins, destination, cohort=cohort)
    hashes = {p.name: digest(p) for p in sorted((destination/'inputs').iterdir())}
    reference = Path('/var/lib/ambit-option-b/references')/cohort/flow/'reference.json'
    fixture = dict(**assignment, project=str(destination), inputs=hashes, absent=sorted(pins.keys()-hashes.keys()),
                   readme=digest(destination/'README.md'), prompt=digest(HERE/'prompt.txt'),
                   reference=digest(reference))
    if publish(trial/'project.json', fixture) != fixture:
        raise ValueError('Trial fixture mismatch')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trial', type=Path)
    parser.add_argument('flow', choices=['gr4j','noaa','lammps'])
    parser.add_argument('project', type=Path)
    args = parser.parse_args()
    prepare(args.trial, args.flow, args.project)
