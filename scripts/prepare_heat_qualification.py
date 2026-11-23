"""Freeze the fixed White Lion heat cases and the preserved launch inputs."""

from array import array
from hashlib import sha256
import json
from math import fsum, pi, sin
from pathlib import Path

from scripts.prepare_cavity_re100_screen import replace_once
from src.ambit.heat_qualification import CONTRACT, forcing, relative_metrics


TEMP = Path('temp/ambit-heat-v01')
FILES = Path('deploy/ansible/files')
HOSTS = ['white-lion-login', *(f'white-lion-node{i}' for i in range(4, 8))]
IMAGE = '/opt/ambit-workflow-script-qualification/qmpi-20261113-225448/workflow.sif'
RUNTIME_PINS = {
    IMAGE: 'a603452f44502f82bf92e295d137df8f8bfbab522f04c628c7fd3d32871f9cd4',
    '/usr/bin/apptainer': '97c9235cd1e45a0eb673866431ce76dd7aa8ceb4f682e7b839d2929bebb843e2',
    '/usr/local/bin/flexcluster-ambit-srun': 'ab928952c130abe3c40e8b90163486df65e4f207e22694d4757d460cc8cb9ad4',
}


def digest(data: bytes) -> str:
    return sha256(data).hexdigest()


def field_io(adapter: str) -> str:
    start = adapter.index('static PetscErrorCode Viewer(')
    end = adapter.index('\nint main(', start)
    header = '#include <petscviewer.h>\n\n' + adapter[start:end]
    header = replace_once(header, 'PetscInt grid, const char *path)',
                          'PetscInt grid, const char *path,\n'
                          '                                PetscLogDouble *load_s, PetscLogDouble *interp_s)')
    header = replace_once(header, '  PetscInt    nx, ny;\n', '  PetscInt    nx, ny;\n  PetscLogDouble t0, t1, t2;\n')
    header = replace_once(header, '  PetscCall(DMCoarsen(fine, comm, &coarse));',
                          '  PetscCallMPI(MPI_Barrier(comm));\n  PetscCall(PetscTime(&t0));\n'
                          '  PetscCall(DMCoarsen(fine, comm, &coarse));')
    header = replace_once(header, '  PetscCall(DMCreateInterpolation(coarse, fine, &interpolate, NULL));',
                          '  PetscCallMPI(MPI_Barrier(comm));\n  PetscCall(PetscTime(&t1));\n'
                          '  PetscCall(DMCreateInterpolation(coarse, fine, &interpolate, NULL));')
    header = replace_once(header, '  PetscCall(MatInterpolate(interpolate, global, field));',
                          '  PetscCall(MatInterpolate(interpolate, global, field));\n'
                          '  PetscCallMPI(MPI_Barrier(comm));\n  PetscCall(PetscTime(&t2));\n'
                          '  *load_s = t1 - t0;\n  *interp_s = t2 - t1;')
    return header


def direct_check(n: int) -> dict:
    """Solve the discrete interior system by a direct separable sine transform."""
    size = n - 2
    extent = n - 1
    transform = [[sin(pi*i*k/extent) for i in range(1, n-1)] for k in range(1, n-1)]
    rhs = [[forcing(i/extent, j/extent) for i in range(1, n-1)] for j in range(1, n-1)]

    def apply(matrix):
        return [[fsum(x*y for x, y in zip(row, basis)) for basis in transform] for row in matrix]

    x_modes = apply(rhs)
    modes = apply(list(zip(*x_modes)))
    eigenvalues = [4*extent**2 * sin(pi*k/(2*extent))**2 for k in range(1, n-1)]
    for i in range(size):
        for j in range(size):
            modes[i][j] *= (2/extent)**2 / (eigenvalues[i] + eigenvalues[j])
    interior = apply(list(zip(*apply(modes))))
    field = array('d', [0.0]) * (n*n)
    for j, row in enumerate(interior, 1):
        field[j*n+1:j*n+n-1] = array('d', row)
    residual, error = relative_metrics(field, n)
    return dict(grid=n, relative_residual=residual, relative_solution_error=error)


def main() -> None:
    preflight = {}
    for host in HOSTS:
        raw = (TEMP / f'preflight-{host}.json').read_bytes()
        row = json.loads(raw)
        free = row['free_bytes']
        if (row['host'] != host or row['pins'] != RUNTIME_PINS or 'pmi2' not in row['mpi']
                or free['/nfshome'] < 67108864 or free['/'] < 536870912 or free['/dev/shm'] < 67108864):
            raise ValueError(f'heat-screen launch or capacity check failed on {host}')
        preflight[host] = dict(free_bytes=free, sha256=digest(raw))

    cavity = Path('temp/ambit-cavity-re100-v01')
    original_driver = (cavity / 'driver.py').read_bytes()
    original_plan = json.loads((cavity / 'plan.json').read_bytes())
    if digest(original_driver) != original_plan['source_pins']['driver.py']:
        raise ValueError('retained ordinary Slurm driver differs from its pin')
    driver = replace_once(original_driver.decode(), 'ambit-cavity-{case_name}', 'ambit-heat-{case_name}')
    if driver.count('/petsc-build/cavity') != 2:
        raise ValueError('retained launch executable anchors changed')
    driver = driver.replace('/petsc-build/cavity', '/petsc-build/heat')
    adapter = (FILES / 'cavity_petsc_ex19_v01.c').read_bytes()
    sources = {
        'heat.c': (FILES / 'heat_petsc_v01.c').read_text(),
        'field_io.h': field_io(adapter.decode()),
        'driver.py': driver,
        'worker.py': (FILES / 'cavity_worker_v01.py').read_text(),
        'mount_probe.py': (FILES / 'lammps_profile_worker_v01.py').read_text(),
        'profile.py': Path('src/ambit/worker_execution_profiles.py').read_text(),
        'checker.py': Path('src/ambit/heat_qualification.py').read_text(),
        'screen.py': (FILES / 'heat_screen_v01.py').read_text(),
        'petsc.options': (FILES / 'heat_petsc_options_v01.txt').read_text(),
    }
    plan = dict(version='ambit-heat-v01', numerical_contract=CONTRACT, worker_profile='D',
                cases=[dict(name='cold-65', route='cold', grid=65), dict(name='cold-129', route='cold', grid=129),
                       dict(name='warm-129', route='staged', grid=129, seed_from='cold-65')],
                observer='ordinary Slurm and solver logs', runtime_pins=RUNTIME_PINS, preflight=preflight,
                source_pins={name: digest(src.encode()) for name, src in sources.items()},
                parents=dict(ordinary_driver_sha256=digest(original_driver), cavity_field_io_source_sha256=digest(adapter)),
                petsc_version='3.24.4', petsc_build_job='14819',
                petsc_library_sha256='ab3a04a20792db7f6bb7de0cf6de44aef460e117238f5806a97e95cd49a1066b',
                openblas_sha256='1dedc9fee9ca46eb73e1abc9d989093acbb5bf1bb474fe673af7f0591fa4b2d9',
                local_direct_check=[direct_check(n) for n in (65, 129)],
                allocation=dict(nodes=HOSTS[1:], ranks=8, cpus_per_rank=1, memory_mb_per_node=3072, minutes=10))
    for name, content in {**sources, 'plan.json': json.dumps(plan, sort_keys=True, indent=2) + '\n'}.items():
        path = TEMP / name
        with path.open('x') as stream:
            stream.write(content)
        path.chmod(0o400)


if __name__ == '__main__':
    main()
