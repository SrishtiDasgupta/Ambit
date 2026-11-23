"""Run the frozen Re=100 screen with the existing Slurm rank launcher."""

from hashlib import sha256
import json
import os
from pathlib import Path
import pwd
import sys
import tarfile
from types import ModuleType


def load_module(name: str, code: str) -> ModuleType:
    module = ModuleType(name)
    sys.modules[name] = module
    exec(compile(code, name, 'exec'), module.__dict__)
    return module


def main() -> None:
    if os.geteuid() != 0 or os.uname().nodename != 'white-lion-login':
        raise ValueError('the numerical screen must run on the trusted login host')
    spec = json.load(sys.stdin)
    plan, sources, binary_sha = spec['plan'], spec['sources'], spec['binary_sha256']
    for name, code in sources.items():
        if sha256(code.encode()).hexdigest() != plan['source_pins'][name]:
            raise ValueError(f'changed frozen numerical source {name}')
    if set(sources) != set(plan['source_pins']) or plan['selected_grids'] != [17, 33, 65, 129]:
        raise ValueError('the bounded grid screen differs from the frozen specification')
    driver = load_module('cavity_re100_driver', sources['driver.py'])
    checker = load_module('cavity_re100_checker', sources['checker.py'])
    site = load_module('cavity_re100_worker_profiles', sources['profile.py'])
    driver.BUILD = driver.BASE / 'ambit-cavity-re100-v01-link/output'
    if driver.digest(driver.BUILD / 'cavity') != binary_sha or driver.digest(driver.IMAGE) != plan['image_sha256']:
        raise ValueError('relinked adapter or image differs from its pin')
    stat = os.statvfs(driver.BASE)
    if stat.f_bavail * stat.f_frsize < 67108864:
        raise ValueError('insufficient shared output space for the bounded grid screen')

    root = driver.BASE / 'ambit-cavity-re100-v01'
    root.mkdir(0o755)
    contract, private = root / 'contract', root / 'private-checker'
    contract.mkdir()
    private.mkdir(0o700)
    for name, code in sources.items():
        folder = contract if name in ('worker.py', 'mount_probe.py', 'petsc.options') else private
        driver.put(folder / name, code.encode())
    driver.save(private / 'plan.json', plan)
    context = root, contract, private / 'reference.csv', site, vars(checker), None, pwd.getpwnam('user_srishti')
    rows, pair = [], None
    for grid in plan['selected_grids']:
        row = driver.run_case(context, f're100-cold-{grid}', 'D', 'cold', grid)
        rows.append(row)
        if row.get('stop'):
            break
        pair = checker.first_pair([case.get('verdict', dict(grid=case['grid'], converged=False, accurate=False))
                                   for case in rows])
        if pair:
            coarse, fine = pair
            seed_row = rows[-2]
            seed = dict(grid=coarse, job_id=seed_row['job_id'], path=str(Path(seed_row['work']) / 'solution.petsc'),
                        bytes=seed_row['verdict']['artifact_bytes'], sha256=seed_row['verdict']['artifact_sha256'])
            rows.append(driver.run_case(context, f're100-warm-{fine}', 'D', 'staged', fine, seed))
            break
    receipt = dict(plan=plan, binary_sha256=binary_sha, cases=rows, pair=pair)
    driver.save(private / 'summary.json', receipt)
    bundle = private / 'scientific-artifacts.tar.gz'
    pins = {}
    with bundle.open('xb') as output, tarfile.open(fileobj=output, mode='w:gz', compresslevel=1) as archive:
        for path in root.rglob('*'):
            if not path.is_file() or path == bundle:
                continue
            relative = str(path.relative_to(root))
            if path.is_symlink() or any(parent.is_symlink() for parent in path.parents if root in parent.parents):
                raise ValueError('invalid scientific archive path')
            pins[relative] = driver.digest(path)
            archive.add(path, arcname=relative, recursive=False)
    print(json.dumps(dict(**receipt, archive=dict(path=str(bundle), sha256=driver.digest(bundle), files=pins)),
                     sort_keys=True, allow_nan=False))


if __name__ == '__main__':
    main()
