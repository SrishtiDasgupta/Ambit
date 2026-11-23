"""Freeze the first Re=400 screen and, if admitted, its fixed matrix."""

from hashlib import sha256
import json
from pathlib import Path
import re
import sys

from src.ambit.cavity_qualification import ABSOLUTE_RESIDUAL, ACCURACY, GRIDS, first_pair


INPUT = Path('temp/ambit-cavity-re400-v01')
FILES = Path('deploy/ansible/files')
SOURCES = {
    'driver.py': FILES / 'cavity_fixed_v01.py', 'worker.py': FILES / 'cavity_worker_v01.py',
    'mount_probe.py': FILES / 'lammps_profile_worker_v01.py', 'petsc.options': FILES / 'cavity_petsc_options_v01.txt',
    'reference.csv': FILES / 'cavity_ghia_re400_v01.csv',
    'profile.py': Path('src/ambit/worker_execution_profiles.py'),
    'checker.py': Path('src/ambit/cavity_qualification.py'),
}


def pin(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def main() -> None:
    mode = sys.argv[1]
    if mode not in ('screen', 'matrix', 'restart-check'):
        raise ValueError('expected screen, matrix, or restart-check')
    suffix = 'screen-002' if mode == 'screen' else mode
    root = Path(f'temp/ambit-worker-profiles-cavity-{suffix}')
    root.mkdir(mode=0o700, exist_ok=True)
    link_path = INPUT / 'link-002.json'
    link = json.loads(link_path.read_bytes())
    if link['rc'] != 0:
        raise ValueError('the linked runtime has not passed')
    outputs = dict((path, hashed) for hashed, path in re.findall(r'^([0-9a-f]{64})  (/build/[^\n]+)$', link['stdout'], re.M))
    build_path = '/nfshome/user_srishti/ambit-cavity-re400-v01-build-003'
    binaries = {build_path + path.removeprefix('/build'): outputs[path] for path in (
        '/build/output/cavity', '/build/output/libopenblas.so.0')}
    if outputs['/build/cavity_petsc_ex19_v01.c'] != pin(FILES / 'cavity_petsc_ex19_v01.c'):
        raise ValueError('linked binary source differs from the reviewed adapter')
    plan = dict(mode=mode, source_pins={name: pin(path) for name, path in SOURCES.items()},
                runtime_pins=binaries, build_job=link['build_job'], link_receipt_sha256=pin(link_path),
                upstream_ex19_sha256=pin(INPUT / 'ex19.c'), adapter_sha256=pin(FILES / 'cavity_petsc_ex19_v01.c'),
                petsc_tar_sha256=pin(INPUT / 'petsc-3.24.4.tar.gz'), paper_sha256=pin(INPUT / 'ghia-1982.pdf'),
                image_sha256='a603452f44502f82bf92e295d137df8f8bfbab522f04c628c7fd3d32871f9cd4',
                physical=dict(reynolds=400, grashof=0, prandtl=1, lid_velocity=400, side_length=1),
                residual_limit=ABSOLUTE_RESIDUAL, maximum_interior_normalized_error=ACCURACY,
                metric='maximum absolute horizontal centerline velocity error normalized by lid speed',
                observer_stage='obs-stage-20261121-worker-profiles-001',
                allocation=dict(nodes=[f'white-lion-node{i}' for i in range(4, 8)], ranks=8,
                                cpus_per_rank=1, memory_mb_per_node=3072, job_minutes=10),
                measures=['copy bytes and preparation elapsed', 'scheduler wait', 'initialization elapsed',
                          'solver elapsed and iterations', 'step elapsed', 'independent validation elapsed'],
                reuse='conservative full vector PETSc binary MPI-IO, natural x-fast and component-interleaved ordering')
    if mode == 'screen':
        plan['cases'] = [dict(name=f'mpi-{profile.lower()}', profile=profile, route='preflight', grid=0)
                         for profile in 'AD'] + [dict(name=f'cold-{grid}', profile='D', route='cold', grid=grid) for grid in GRIDS]
    else:
        screen = root.parent / 'ambit-worker-profiles-cavity-screen-002'
        fixed = screen / 'fixed-execution.json'
        receipt = json.loads(fixed.read_bytes())
        run = json.loads(receipt['stdout'])
        replay = screen / 'attributed-operations.json'
        validated = screen / 'screen-validation-v02.json'
        check = json.loads(validated.read_bytes())
        if (receipt['rc'] != 0 or not replay.is_file()
                or json.loads(replay.read_bytes())['receipt_sha256'] != pin(fixed)
                or check['fixed_receipt_sha256'] != pin(fixed)
                or check['original_checker_sha256'] != run['plan']['source_pins']['checker.py']
                or check['checker_sha256'] != plan['source_pins']['checker.py']
                or check['scientific_manifest_sha256'] != pin(screen / 'scientific-artifacts.json')
                or any(run['plan']['source_pins'][name] != plan['source_pins'][name]
                       for name in SOURCES if name not in ('checker.py', 'driver.py'))
                or any(run['plan'][name] != plan[name] for name in ('runtime_pins', 'physical',
                       'residual_limit', 'maximum_interior_normalized_error', 'observer_stage', 'allocation'))):
            raise ValueError('screen evidence differs or is unavailable')
        verified = [case.get('verdict', dict(grid=case['grid'], converged=False, accurate=False))
                    for case in check['cases']]
        selected = first_pair(verified)
        if (list(selected) if selected else None) != check['pair']:
            raise ValueError('screen selection does not reproduce from the frozen rule')
        if mode == 'matrix':
            if selected is None or any(host.get('coverage') != 'all-native-sources'
                                       for host in json.loads(replay.read_bytes())['hosts'].values()):
                raise ValueError('screen has no admitted pair or full capture replay')
            coarse, fine = selected
        else:
            coarse, fine = 17, 33
            first_two = verified[:2]
            if (selected is not None or [row['grid'] for row in first_two] != [coarse, fine]
                    or any(not row['converged'] or row['accurate'] for row in first_two)):
                raise ValueError('restart diagnostic requires no admitted pair and two converged accuracy misses')
        [seed] = [case for case in run['cases'] if case['grid'] == coarse]
        [accepted] = [case for case in check['cases'] if case['grid'] == coarse and case['job_id'] == seed['job_id']]
        plan.update(seed=dict(grid=coarse, job_id=seed['job_id'], path=str(Path(seed['work']) / 'solution.petsc'),
                              sha256=accepted['verdict']['artifact_sha256'], bytes=accepted['verdict']['artifact_bytes'],
                              source_order=['u', 'v', 'omega', 'temperature'], seconds=seed['total_seconds']),
                    screen_sha256=pin(fixed), screen_replay_sha256=pin(replay), screen_validation_sha256=pin(validated),
                    screen_driver_sha256=run['plan']['source_pins']['driver.py'])
        if mode == 'matrix':
            plan.update(pair=[coarse, fine], repeats=3)
            routes = {'ad': ('A', 'direct'), 'as': ('A', 'staged'), 'ds': ('D', 'staged'), 'dc': ('D', 'cold')}
            orders = [('ad', 'as', 'dc', 'ds'), ('ds', 'dc', 'as', 'ad'), ('as', 'ds', 'ad', 'dc')]
            plan['cases'] = [dict(name=f'b{b}-{key}', profile=routes[key][0], route=routes[key][1], grid=fine)
                             for b, order in enumerate(orders, 1) for key in order]
        else:
            plan['purpose'] = 'Verify saved-vector reload and independently check interpolation across two jobs.'
            plan['cases'] = [dict(name='restart-33', profile='D', route='staged', grid=fine)]
    with (root / 'plan.json').open('x') as stream:
        json.dump(plan, stream, sort_keys=True, indent=2)
        stream.write('\n')
    (root / 'plan.json').chmod(0o400)


if __name__ == '__main__':
    main()
