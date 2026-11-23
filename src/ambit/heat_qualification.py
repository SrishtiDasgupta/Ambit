"""Check the versioned scalar heat fixture from its saved natural-order fields."""

from array import array
from hashlib import sha256
import json
from math import cos, exp, fsum, isclose, isfinite, pi, sin, sqrt
from pathlib import Path
import struct
import sys


RESIDUAL_LIMIT = 1e-9
ACCURACY_LIMIT = 1e-4
GUESS_LIMIT = 5e-14
CONTRACT = {
    'equation': 'negative_laplacian', 'domain': 'unit_square', 'boundary': 'zero_dirichlet',
    'exact_field': 'exp(x+y)*sin(pi*x)*sin(pi*y)', 'stencil': 'five_point',
    'residual_limit': RESIDUAL_LIMIT, 'accuracy_limit': ACCURACY_LIMIT,
    'maximum_guess_difference': GUESS_LIMIT, 'grids': [65, 129],
}


def exact(x: float, y: float) -> float:
    return exp(x + y) * sin(pi * x) * sin(pi * y)


def forcing(x: float, y: float) -> float:
    sx, sy = sin(pi * x), sin(pi * y)
    return exp(x + y) * (2 * (pi*pi - 1) * sx * sy - 2*pi * (cos(pi*x) * sy + sx * cos(pi*y)))


def read_field(path: Path, n: int) -> array:
    raw = path.read_bytes()
    if len(raw) != 8 + 8*n*n or struct.unpack_from('>ii', raw) != (1211214, n*n):
        raise ValueError('invalid real64 PETSc binary vector or field dimensions')
    values = array('d', raw[8:])
    if sys.byteorder == 'little':
        values.byteswap()
    if not all(map(isfinite, values)):
        raise ValueError('saved heat field has nonfinite entries')
    return values


def interpolate(coarse: array, nc: int, nf: int) -> array:
    if nf != 2*nc - 1 or len(coarse) != nc*nc:
        raise ValueError('heat restart requires adjacent nested square grids')

    def values():
        for j in range(nf):
            low, parity_y = divmod(j, 2)
            high = low + parity_y
            for i in range(nf):
                left, parity_x = divmod(i, 2)
                right = left + parity_x
                yield 0.25 * (coarse[low*nc + left] + coarse[low*nc + right]
                              + coarse[high*nc + left] + coarse[high*nc + right])

    return array('d', values())


def _boundary_indices(n: int):
    yield from range(n)
    yield from range(n*(n-1), n*n)
    for j in range(1, n-1):
        yield j*n
        yield j*n + n-1


def project_boundary(source: Path, destination: Path, n: int) -> dict:
    """Write a derived field with exactly prescribed boundaries and identical interior bytes."""
    values = read_field(source, n)
    raw = bytearray(source.read_bytes())
    source_pin = sha256(raw).hexdigest()
    for index in _boundary_indices(n):
        struct.pack_into('>d', raw, 8 + 8*index, 0)
    with destination.open('xb') as stream:
        stream.write(raw)
    destination.chmod(0o444)
    return dict(source_sha256=source_pin, artifact_sha256=sha256(raw).hexdigest(), artifact_bytes=len(raw),
                maximum_original_boundary=max(abs(values[k]) for k in _boundary_indices(n)))


def relative_metrics(values: array, n: int) -> tuple[float, float]:
    """Apply the physical five-point operator with algebraic boundary elimination."""
    squared_residuals = [values[k]**2 for k in _boundary_indices(n)]
    squared_rhs, squared_error, squared_reference = [], [], []
    for j in range(1, n-1):
        y = j / (n-1)
        for i in range(1, n-1):
            x = i / (n-1)
            k = j*n + i
            neighbor_sum = fsum(values[index] for index, included in (
                (k-1, i > 1), (k+1, i < n-2), (k-n, j > 1), (k+n, j < n-2)) if included)
            rhs, reference = forcing(x, y), exact(x, y)
            residual = ((4*values[k] - neighbor_sum) * (n-1)**2) - rhs
            squared_residuals.append(residual**2)
            squared_rhs.append(rhs**2)
            squared_error.append((values[k] - reference)**2)
            squared_reference.append(reference**2)
    return sqrt(fsum(squared_residuals) / fsum(squared_rhs)), sqrt(fsum(squared_error) / fsum(squared_reference))


def verify(work: Path, plan: Path, job: str, grid: int, seed: Path | None, seed_grid: int | None) -> dict:
    if json.loads(plan.read_bytes())['numerical_contract'] != CONTRACT:
        raise ValueError('independent checker and frozen heat contract disagree')
    solver = json.loads((work / 'solver.json').read_bytes())
    expected = dict(job=job, step='0', grid=grid, ranks=8, ordering='x-fast-natural', scalar='float64',
                    source_grid=seed_grid or 0, initialization='staged-warm' if seed else 'zero',
                    initial_guess_nonzero=seed is not None, ksp='cg', pc='gamg', norm='unpreconditioned')
    if any(solver.get(key) != value for key, value in expected.items()):
        raise ValueError('solver receipt disagrees with the assigned job, geometry or solver setup')
    path = work / 'solution.petsc'
    field, initial = read_field(path, grid), read_field(work / 'initial.petsc', grid)
    if seed is not None and seed_grid is not None:
        source = read_field(seed, seed_grid)
        guess_error = max(abs(a-b) for a, b in zip(initial, interpolate(source, seed_grid, grid)))
        if not any(initial) or any(source[k] for k in _boundary_indices(seed_grid)):
            raise ValueError('reused field or its boundary values contradict the staged warm start')
    else:
        guess_error = max(map(abs, initial))
    initial_boundary = max(abs(initial[k]) for k in _boundary_indices(grid))
    solved_boundary = max(abs(field[k]) for k in _boundary_indices(grid))
    if initial_boundary != 0 or guess_error > (GUESS_LIMIT if seed else 0):
        raise ValueError('saved initial field or its zero Dirichlet values disagree with the independent check')

    residual, error = relative_metrics(field, grid)
    initial_residual, _ = relative_metrics(initial, grid)
    if (not isclose(residual, solver['true_relative_residual'], rel_tol=1e-5, abs_tol=5e-12)
            or not isclose(initial_residual, solver['initial_relative_residual'], rel_tol=1e-10, abs_tol=5e-12)):
        raise ValueError('independent residual and PETSc matrix residual disagree')
    converged = solver['reason_code'] > 0 and residual <= RESIDUAL_LIMIT
    accurate = error <= ACCURACY_LIMIT
    return dict(grid=grid, converged=converged, accurate=accurate, passed=converged and accurate,
                relative_residual=residual, relative_solution_error=error, initial_relative_residual=initial_residual,
                max_interpolation_error=guess_error, max_initial_boundary_departure=initial_boundary,
                max_solved_boundary_departure=solved_boundary,
                artifact_sha256=sha256(path.read_bytes()).hexdigest(), artifact_bytes=path.stat().st_size, solver=solver)
