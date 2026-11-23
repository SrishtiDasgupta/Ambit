"""Run a short rank control or the frozen two-job heat attribution check."""

from hashlib import sha256
import json
import os
from pathlib import Path
import pwd
import sys
import tarfile
from types import ModuleType


def load(name: str, source: str) -> ModuleType:
    module = ModuleType(name)
    sys.modules[name] = module
    exec(compile(source, name, 'exec'), module.__dict__)
    return module


def main() -> None:
    if os.geteuid() != 0 or os.uname().nodename != 'white-lion-login':
        raise ValueError('the heat profile controller must run on the trusted login host')
    spec = json.load(sys.stdin)
    plan, sources, scope = spec['plan'], spec['sources'], spec['scope']
    revision = plan['observer_stage'].rsplit('-', 1)[1]
    expected = {
        f'ambit-worker-profiles-heat-ctl-{revision}': [dict(case='capture-control', route='staged', profile='D')],
        f'ambit-worker-profiles-heat-{revision}': [dict(case='a-direct', route='direct', profile='A'),
                                          dict(case='d-staged', route='staged', profile='D')],
    }
    if revision not in ('001', '002') or plan['run_id'] not in expected or expected[plan['run_id']] != plan['cases']:
        raise ValueError('unsupported heat cases')
    if scope != f'/sys/fs/cgroup/ambit-noaa-obs-stage-20261122-heat-fs-{revision}':
        raise ValueError('unexpected trusted login preparation capture scope')
    if set(sources) != set(plan['source_pins']) or any(
            sha256(code.encode()).hexdigest() != plan['source_pins'][name] for name, code in sources.items()):
        raise ValueError('fixed heat profile source changed')
    driver = load('heat_profile_driver', sources['driver.py'])
    profiles = load('heat_profile_selection', sources['profile.py'])
    checker = load('heat_profile_checker', sources['checker.py'])
    if plan['numerical_contract'] != checker.CONTRACT:
        raise ValueError('fixed heat numerical contract changed')
    driver.BUILD = driver.BASE / 'ambit-heat-v01-link/output'
    seed = plan['seed']
    for path, pin in {**plan['runtime_pins'], driver.BUILD / 'heat': plan['binary_sha256'],
                      driver.BUILD / 'libopenblas.so.0': plan['openblas_sha256'], seed['path']: seed['sha256']}.items():
        if driver.digest(path) != pin:
            raise ValueError(f'heat profile runtime or input changed: {path}')
    if (seed['sha256'], seed['bytes'], Path(seed['path']).stat().st_size, seed['job_id']) != (
            'fdbbaf6c85cf2c1bdf4a6a1a5b49249b6807c9917c3c1d39c202c9828ab6c4ce', 33808, 33808, '14834'):
        raise ValueError('incorrect verified coarse artifact')

    if plan['kind'] == 'control':
        def verify_probe(work, reference, job, grid, staged, seed_grid):
            probe = dict(path='/job-inputs/seed.petsc', bytes=33808, sha256=seed['sha256'])
            receipts = [json.loads((work / f'control-{rank}.json').read_bytes()) for rank in range(8)]
            if any(receipt != dict(probe, rank=rank) for rank, receipt in enumerate(receipts)):
                raise ValueError('the eight planned rank opens did not verify the control bytes')
            return dict(passed=True, rank_opens=receipts)
        checker.verify = verify_probe

    root = driver.BASE / plan['run_id']
    root.mkdir(0o755)
    contract, private = root / 'contract', root / 'private-checker'
    contract.mkdir()
    private.mkdir(0o700)
    for name, code in sources.items():
        folder = contract if name in ('worker.py', 'mount_probe.py', 'petsc.options', 'control.py') else private
        driver.put(folder / name, code.encode())
    driver.save(private / 'plan.json', plan)
    context = root, contract, private / 'plan.json', profiles, vars(checker), scope, pwd.getpwnam('user_srishti')
    cases = []
    for cell in plan['cases']:
        row = driver.run_case(context, cell['case'], cell['profile'], cell['route'], 129, seed)
        cases.append(row)
        directory = root / cell['case']
        row['input_objects'] = {}
        for role, path in (('project', directory / 'project/seed.petsc'),
                           ('staged', directory / 'view/job-inputs/seed.petsc')):
            if path.is_file():
                info = path.stat()
                row['input_objects'][role] = dict(path=str(path), bytes=info.st_size, inode=info.st_ino,
                                                  sha256=driver.digest(path))
        driver.save(private / f"{cell['case']}-receipt.json", row)
        if row.get('stop'):
            break
    bundle = private / 'scientific-artifacts.tar.gz'
    pins = {}
    with bundle.open('xb') as output, tarfile.open(fileobj=output, mode='w:gz', compresslevel=1, dereference=True) as archive:
        for path in sorted(root.rglob('*')):
            if path.is_symlink():
                raise ValueError('unexpected alias in heat profile evidence')
            if path.is_file() and path != bundle:
                relative = str(path.relative_to(root))
                pins[relative] = driver.digest(path)
                archive.add(path, arcname=relative, recursive=False)
    print(json.dumps(dict(plan=plan, cases=cases, archive=dict(path=str(bundle), sha256=driver.digest(bundle), files=pins)),
                     sort_keys=True, allow_nan=False))


if __name__ == '__main__':
    main()
