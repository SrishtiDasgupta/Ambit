"""Independent checker for the pinned, isothermal PETSc cavity benchmark."""

from __future__ import annotations

from array import array
import csv
from hashlib import sha256
import json
import math
from pathlib import Path
import struct
import sys


GRIDS = (17, 33, 65, 129, 257, 513)
FIELDS = ('u', 'v', 'omega', 'temperature')
LID = 400.0
ACCURACY = 0.02
ABSOLUTE_RESIDUAL = 1e-7


def read_vector(path: Path, n: int) -> array:
    """Read a PETSc natural-order Vec with int32 header and real64 scalars."""
    raw = path.read_bytes()
    count = 4 * n * n
    if len(raw) != 8 + 8 * count or struct.unpack_from('>ii', raw) != (1211214, count):
        raise ValueError('PETSc vector header or length disagrees with the field dimensions')
    field = array('d', raw[8:])
    if sys.byteorder == 'little':
        field.byteswap()
    if not all(map(math.isfinite, field)):
        raise ValueError('PETSc field contains a non-finite value')
    return field


def centerline(field: array, n: int, y: float, lid: float = LID) -> float:
    """Linearly interpolate horizontal velocity at x=1/2 on the odd grid."""
    position = y * (n - 1)
    row = min(int(position), n - 2)
    fraction = position - row
    center = 4 * (row * n + n // 2)
    return ((1 - fraction) * field[center] + fraction * field[center + 4 * n]) / lid


def bilinear(coarse: array, n: int, fine: int) -> array:
    """Interpolate each of the four natural-order components independently."""
    if fine != 2 * n - 1 or len(coarse) != 4 * n * n:
        raise ValueError('warm start requires adjacent nested grids and four components')
    field = array('d')
    for j in range(fine):
        j0 = j // 2
        j1 = j0 + j % 2
        for i in range(fine):
            i0 = i // 2
            i1 = i0 + i % 2
            a, b, c, d = (4 * (row * n + col) for row, col in ((j0, i0), (j0, i1), (j1, i0), (j1, i1)))
            field.extend(0.25 * (coarse[a + component] + coarse[b + component]
                                 + coarse[c + component] + coarse[d + component]) for component in range(4))
    return field


def verify_guess(guess: array, fine: int, coarse: array | None, n: int | None) -> float:
    if coarse is None:
        return max(map(abs, guess))
    if n is None:
        raise ValueError('warm start has no source grid')
    return max(abs(observed - expected) for observed, expected in zip(guess, bilinear(coarse, n, fine)))


def residual_l2(field: array, n: int, lid: float = LID) -> float:
    """Recompute the ex19 algebraic residual on a unit square with Gr=0, Pr=1."""
    h, stride = 1 / (n - 1), 4 * n

    def contributions():
        for j in range(n):
            for i in range(n):
                k = 4 * (j * n + i)
                u, v, omega, temp = field[k:k + 4]
                # The side-wall equations take precedence at all four corners.
                if i == 0:
                    yield u*u + v*v + (omega - (field[k + 5] - v) / h)**2 + temp*temp
                elif i == n - 1:
                    yield u*u + v*v + (omega - (v - field[k - 3]) / h)**2 + temp*temp
                elif j == 0:
                    yield u*u + v*v + (omega + (field[k + stride] - u) / h)**2 + (temp - field[k + stride + 3])**2
                elif j == n - 1:
                    yield (u - lid)**2 + v*v + (omega + (u - field[k - stride]) / h)**2 + (temp - field[k - stride + 3])**2
                else:
                    def diffusion(c, value):
                        return ((2 * value - field[k + c - 4] - field[k + c + 4])
                                + (2 * value - field[k + c - stride] - field[k + c + stride]))

                    def advect(c, value):
                        left = value - field[k + c - 4] if u >= 0 else field[k + c + 4] - value
                        below = value - field[k + c - stride] if v >= 0 else field[k + c + stride] - value
                        return h * (u * left + v * below)

                    fu = diffusion(0, u) - 0.5 * h * (field[k + stride + 2] - field[k - stride + 2])
                    fv = diffusion(1, v) + 0.5 * h * (field[k + 6] - field[k - 2])
                    yield fu*fu + fv*fv + (diffusion(2, omega) + advect(2, omega))**2 + (diffusion(3, temp) + advect(3, temp))**2

    return math.sqrt(math.fsum(contributions()))


def first_pair(rows: list[dict]) -> tuple[int, int] | None:
    for coarse, fine in zip(rows, rows[1:]):
        if (fine['grid'] == 2 * coarse['grid'] - 1 and coarse['converged'] and not coarse['accurate']
                and fine['converged'] and fine['accurate']):
            return coarse['grid'], fine['grid']
    return None


def verify(work: Path, reference: Path, job: str, grid: int, seed: Path | None,
           seed_grid: int | None) -> dict:
    receipt = json.loads((work / 'solver.json').read_bytes())
    expected = {'job': job, 'step': '0', 'grid': grid, 'ranks': 8, 'lid': LID, 'grashof': 0,
                'prandtl': 1, 'source_grid': seed_grid or 0, 'initialization': 'warm' if seed else 'cold',
                'ordering': 'x-fast-cell-interleaved', 'scalar': 'float64', 'fields': list(FIELDS)}
    if any(receipt.get(key) != value for key, value in expected.items()):
        raise ValueError('solver receipt disagrees with the assigned job or physics')
    path = work / 'solution.petsc'
    field = read_vector(path, grid)
    guess = read_vector(work / 'initial.petsc', grid)
    source = read_vector(seed, seed_grid) if seed is not None and seed_grid is not None else None
    guess_error = verify_guess(guess, grid, source, seed_grid)
    if guess_error > 1e-10 or max(map(abs, field[3::4])) > 1e-9:
        raise ValueError('the initialized field or isothermal temperature check failed')
    evaluated = residual_l2(field, grid)
    measured = receipt['residual_l2']
    if not math.isfinite(measured) or not math.isclose(evaluated, measured, rel_tol=1e-12, abs_tol=5e-10):
        raise ValueError('independent residual differs from the solver residual')
    with reference.open() as stream:
        samples = [(float(row['y']), float(row['u_over_lid'])) for row in csv.DictReader(stream)]
    if len(samples) != 17 or len({y for y, _ in samples}) != 17:
        raise ValueError('wrong Table I reference coordinates')
    profile = [(y, expected_u, centerline(field, grid, y)) for y, expected_u in samples if 0 < y < 1]
    error = max(abs(u - expected_u) for _, expected_u, u in profile)
    converged = receipt['reason_code'] > 0 and max(evaluated, measured) <= ABSOLUTE_RESIDUAL
    accurate = error <= ACCURACY
    return dict(grid=grid, converged=converged, accurate=accurate, passed=converged and accurate,
                maximum_error=error, residual_l2=evaluated, guess_max_error=guess_error, samples=profile,
                artifact_sha256=sha256(path.read_bytes()).hexdigest(), artifact_bytes=path.stat().st_size,
                fields=FIELDS, solver=receipt)
