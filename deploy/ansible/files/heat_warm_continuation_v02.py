"""Finish the single outstanding heat case after checking the raw cold fields."""

from hashlib import sha256
import json
import os
from pathlib import Path
import pwd
import sys
import tarfile
import time
from types import ModuleType


def load(name: str, source: str) -> ModuleType:
    module = ModuleType(name)
    sys.modules[name] = module
    exec(compile(source, name, 'exec'), module.__dict__)
    return module


def main() -> None:
    if os.geteuid() != 0 or os.uname().nodename != 'white-lion-login':
        raise ValueError('heat continuation must run on the trusted login host')
    spec = json.load(sys.stdin)
    continuation, original, sources = spec['continuation'], spec['original'], spec['sources']
    frozen = original['plan']
    if (continuation['remaining_case'] != 'warm-129' or original['stop'] !=
            'The requested warm solve has no verified converged coarse field.'
            or [row['case'] for row in original['cases']] != ['cold-65', 'cold-129']
            or [row['job_id'] for row in original['cases']] != continuation['cold_job_ids']):
        raise ValueError('the retained run has no unique outstanding case')
    for name, source in sources.items():
        pin = continuation['checker_sha256'] if name == 'checker.py' else frozen['source_pins'][name]
        if sha256(source.encode()).hexdigest() != pin:
            raise ValueError(f'fixed or continuation source changed: {name}')
    driver = load('heat_continuation_driver', sources['driver.py'])
    checker = load('heat_continuation_checker', sources['checker.py'])
    profiles = load('heat_continuation_profiles', sources['profile.py'])
    driver.BUILD = driver.BASE / 'ambit-heat-v01-link/output'
    for path, pin in {**frozen['runtime_pins'], driver.BUILD / 'heat': continuation['binary_sha256'],
                      driver.BUILD / 'libopenblas.so.0': frozen['openblas_sha256'],
                      Path(original['archive']['path']): continuation['cold_archive_sha256']}.items():
        if driver.digest(path) != pin:
            raise ValueError(f'heat continuation runtime or cold archive changed: {path}')
    info = os.statvfs(driver.BASE)
    if info.f_bavail * info.f_frsize < 67108864:
        raise ValueError('insufficient shared scratch before warm submission')

    root = driver.BASE / 'ambit-heat-v01-continuation-001'
    root.mkdir(0o755)
    contract, private = root / 'contract', root / 'private-checker'
    contract.mkdir()
    private.mkdir(0o700)
    plan = private / 'plan.json'
    driver.save(plan, frozen)
    driver.save(private / 'continuation.json', continuation)
    for name, code in sources.items():
        folder = contract if name in ('worker.py', 'mount_probe.py', 'petsc.options') else private
        driver.put(folder / name, code.encode())

    def project(work: Path, n: int, verdict: dict, destination: Path) -> dict:
        started = time.monotonic()
        info = checker.project_boundary(work / 'solution.petsc', destination, n)
        residual, error = checker.relative_metrics(checker.read_field(destination, n), n)
        if not verdict['converged'] or info['source_sha256'] != verdict['artifact_sha256'] or residual > checker.RESIDUAL_LIMIT:
            raise ValueError('raw and exact-boundary heat fields must both satisfy the same residual contract')
        if error != verdict['relative_solution_error']:
            raise ValueError('boundary projection changed the independent interior error')
        return dict(**info, relative_residual=residual, relative_solution_error=error,
                    seconds=time.monotonic() - started, path=str(destination))

    cold = []
    for case in original['cases']:
        work, n = Path(case['work']), case['grid']
        for name in ('solver.json', 'solution.petsc', 'initial.petsc'):
            expected = original['archive']['files'][f"{case['case']}/work/{name}"]
            if driver.digest(work / name) != expected:
                raise ValueError(f'an original cold source field changed: {work / name}')
        started = time.monotonic()
        verdict = checker.verify(work, plan, case['job_id'], n, None, None)
        elapsed = time.monotonic() - started
        view = project(work, n, verdict, private / f'cold-{n}-dirichlet.petsc')
        cold.append(dict(job_id=case['job_id'], case=case['case'], raw_verdict=verdict, projection=view,
                         independent_recheck_seconds=elapsed))

    coarse = cold[0]
    seed = dict(grid=65, job_id=coarse['job_id'], path=coarse['projection']['path'], bytes=coarse['projection']['artifact_bytes'],
                sha256=coarse['projection']['artifact_sha256'], raw_coarse_sha256=coarse['raw_verdict']['artifact_sha256'])
    context = root, contract, plan, profiles, vars(checker), None, pwd.getpwnam('user_srishti')
    warm = driver.run_case(context, 'warm-129', 'D', 'staged', 129, seed)
    if warm.get('verdict', {}).get('converged'):
        warm['projection'] = project(Path(warm['work']), 129, warm['verdict'], private / 'warm-129-dirichlet.petsc')
    receipt = dict(continuation=continuation, original_cold_rechecks=cold, warm=warm)
    driver.save(private / 'summary.json', receipt)
    bundle = private / 'scientific-artifacts.tar.gz'
    pins = {}
    with bundle.open('xb') as output, tarfile.open(fileobj=output, mode='w:gz', compresslevel=1, dereference=True) as archive:
        for path in sorted(root.rglob('*')):
            if path.is_symlink():
                raise ValueError('unexpected alias in retained heat-continuation evidence')
            if path.is_file() and path != bundle:
                relative = str(path.relative_to(root))
                pins[relative] = driver.digest(path)
                archive.add(path, arcname=relative, recursive=False)
    print(json.dumps(dict(**receipt, archive=dict(path=str(bundle), sha256=driver.digest(bundle), files=pins)),
                     sort_keys=True, allow_nan=False))


if __name__ == '__main__':
    main()
