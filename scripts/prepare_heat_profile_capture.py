"""Freeze the heat attribution pair and a separate non-scientific rank control."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import tarfile

from scripts.prepare_cavity_re100_screen import replace_once


def pin(data: bytes) -> str:
    return sha256(data).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--revision', choices=('001', '002'), default='001')
    revision = parser.parse_args().revision
    root = Path('temp/ambit-heat-v01')
    prior = root / 'continuation-001'
    original = json.loads((root / 'plan.json').read_bytes())
    continuation = json.loads(json.loads((prior / 'execution.json').read_bytes())['stdout'])
    independent = json.loads((root / 'independent-recheck.json').read_bytes())
    files = Path('deploy/ansible/files')
    seed = dict(continuation['warm']['seed'])
    if pin((prior / 'scientific-artifacts.tar.gz').read_bytes()) != continuation['archive']['sha256']:
        raise ValueError('retained heat continuation archive changed')
    with tarfile.open(prior / 'scientific-artifacts.tar.gz') as archive:
        with archive.extractfile('private-checker/cold-65-dirichlet.petsc') as field:
            seed_bytes = field.read()
    if ((len(seed_bytes), pin(seed_bytes)) != (33808, 'fdbbaf6c85cf2c1bdf4a6a1a5b49249b6807c9917c3c1d39c202c9828ab6c4ce')
            or seed['sha256'] != pin(seed_bytes) or seed['path'] != continuation['original_cold_rechecks'][0]['projection']['path']
            or seed['sha256'] != independent['checks'][0]['exact_boundary_copy']['artifact_sha256']):
        raise ValueError('named exact-boundary coarse seed is unavailable or disagrees')
    sources = {name: (root / name).read_text() for name in ('driver.py', 'profile.py', 'worker.py', 'mount_probe.py', 'petsc.options')}
    if any(pin(content.encode()) != original['source_pins'][name] for name, content in sources.items()):
        raise ValueError('retained heat runtime source changed')
    sources.update({'checker.py': (prior / 'checker.py').read_text(), 'screen.py': (files / 'heat_profile_fixed_v01.py').read_text()})
    if pin(sources['checker.py'].encode()) != continuation['continuation']['checker_sha256']:
        raise ValueError('revised heat checker changed')
    base = {name: original[name] for name in ('numerical_contract', 'runtime_pins', 'openblas_sha256', 'allocation')}
    base.update(observer_stage=f'obs-stage-20261122-heat-fs-{revision}', source_selection='filesystem-attribution-v1',
                enabled_sources=['process', 'success', 'filesystem', 'slurm-spank-notices'],
                seed=seed, binary_sha256=independent['binary_sha256'],
                original_heat_plan_sha256=pin((root / 'plan.json').read_bytes()),
                original_heat_recheck_sha256=pin((root / 'independent-recheck.json').read_bytes()))
    for kind, run, cases in (
            ('control', f'ambit-worker-profiles-heat-ctl-{revision}', [dict(case='capture-control', route='staged', profile='D')]),
            ('heat-pair', f'ambit-worker-profiles-heat-{revision}', [dict(case='a-direct', route='direct', profile='A'),
                                                           dict(case='d-staged', route='staged', profile='D')])):
        selected = dict(sources)
        if kind == 'control':
            selected['control.py'] = (files / 'heat_profile_control_v01.py').read_text()
            driver = replace_once(selected['driver.py'], "    binds = (*site.approved_mounts",
                "    science = ['/usr/bin/python3', '-I', '-B', '/contract/control.py', '/job-inputs/seed.petsc']\n"
                "    binds = (*site.approved_mounts")
            selected['driver.py'] = replace_once(driver, "            (work / 'solution.petsc').chmod(0o444)\n"
                "            (work / 'initial.petsc').chmod(0o444)\n", '')
        plan = dict(**base, kind=kind, run_id=run, cases=cases,
                    source_pins={name: pin(content.encode()) for name, content in selected.items()})
        target = Path('temp') / run
        target.mkdir(mode=0o700)
        for name, data in dict(**selected, **{'plan.json': json.dumps(plan, sort_keys=True, indent=2)+'\n'}).items():
            (target / name).write_text(data)
            (target / name).chmod(0o400)


if __name__ == '__main__':
    main()
