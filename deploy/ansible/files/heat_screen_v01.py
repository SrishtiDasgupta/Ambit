"""Operate the three fixed D-profile heat cases using ordinary Slurm evidence."""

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
        raise ValueError('the fixed heat screen runs on the trusted login host')
    spec = json.load(sys.stdin)
    plan, sources, link = spec['plan'], spec['sources'], spec['link']
    if set(sources) != set(plan['source_pins']) or any(
            sha256(code.encode()).hexdigest() != plan['source_pins'][name] for name, code in sources.items()):
        raise ValueError('frozen heat-screen source differs')
    driver = load('heat_fixed_driver', sources['driver.py'])
    checker = load('heat_independent_checker', sources['checker.py'])
    profiles = load('heat_worker_profiles', sources['profile.py'])
    driver.BUILD = driver.BASE / 'ambit-heat-v01-link/output'
    for path, expected in {**plan['runtime_pins'], driver.BUILD / 'heat': link['binary_sha256'],
                           driver.BUILD / 'libopenblas.so.0': plan['openblas_sha256']}.items():
        if driver.digest(path) != expected:
            raise ValueError(f'heat runtime file changed before submission: {path}')
    if (plan['version'] != 'ambit-heat-v01' or plan['worker_profile'] != 'D'
            or plan['numerical_contract'] != checker.CONTRACT or plan['cases'] != [
                dict(name='cold-65', route='cold', grid=65), dict(name='cold-129', route='cold', grid=129),
                dict(name='warm-129', route='staged', grid=129, seed_from='cold-65')]):
        raise ValueError('fixed heat cases or numerical contract changed')
    info = os.statvfs(driver.BASE)
    if info.f_bavail * info.f_frsize < 67108864:
        raise ValueError('shared scratch failed the fixed screen space check')

    root = driver.BASE / plan['version']
    root.mkdir(0o755)
    contract, private = root / 'contract', root / 'private-checker'
    contract.mkdir()
    private.mkdir(0o700)
    for name, code in sources.items():
        folder = contract if name in ('worker.py', 'mount_probe.py', 'petsc.options') else private
        driver.put(folder / name, code.encode())
    driver.save(private / 'plan.json', plan)
    driver.save(private / 'link.json', link)
    context = root, contract, private / 'plan.json', profiles, vars(checker), None, pwd.getpwnam('user_srishti')
    cases = []
    stop = None
    for assignment in plan['cases']:
        seed = None
        if 'seed_from' in assignment:
            coarse = cases[0]
            verdict = coarse.get('verdict', {})
            if not verdict.get('converged'):
                stop = 'The requested warm solve has no verified converged coarse field.'
                break
            seed = dict(grid=65, job_id=coarse['job_id'], path=str(Path(coarse['work']) / 'solution.petsc'),
                        bytes=verdict['artifact_bytes'], sha256=verdict['artifact_sha256'])
        row = driver.run_case(context, assignment['name'], 'D', assignment['route'], assignment['grid'], seed)
        cases.append(row)
        if row.get('stop'):
            stop = 'Submission or completion requires reconciliation.'
            break
    receipt = dict(plan=plan, link=link, cases=cases, stop=stop)
    driver.save(private / 'summary.json', receipt)
    bundle = private / 'scientific-artifacts.tar.gz'
    pins = {}
    with bundle.open('xb') as output, tarfile.open(fileobj=output, mode='w:gz', compresslevel=1, dereference=True) as archive:
        for path in sorted(root.rglob('*')):
            if path.is_symlink():
                raise ValueError('unexpected alias in heat-screen scientific evidence')
            if not path.is_file() or path == bundle:
                continue
            relative = str(path.relative_to(root))
            pins[relative] = driver.digest(path)
            archive.add(path, arcname=relative, recursive=False)
    print(json.dumps(dict(**receipt, archive=dict(path=str(bundle), sha256=driver.digest(bundle), files=pins)),
                     sort_keys=True, allow_nan=False))


if __name__ == '__main__':
    main()
