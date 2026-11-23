# Fixed heat-conduction refinement screen

The manufactured problem solves the negative Laplacian on the unit square
with zero Dirichlet boundary values. The analytic field is
`exp(x+y)*sin(pi*x)*sin(pi*y)`. Applying the negative Laplacian gives the
frozen forcing in the solver and checker. The five-point stencil omits
boundary columns from interior equations and uses uncoupled identity rows
for the prescribed boundary values. The interior block is the standard
symmetric positive definite Dirichlet matrix. Storing the boundary values
keeps PETSc's natural full-grid binary format and physical interpolation
coordinates consistent across separate jobs.

The pinned solve uses PETSc 3.24.4 conjugate gradients with GAMG aggregation
and Chebyshev/Jacobi smoothing. The absolute unpreconditioned KSP threshold
equals `1e-9` times the right-hand-side norm on the assigned grid, so both
fine starts use the same threshold. The independent checker applies the
stencil to the saved field and separately checks a relative interior
solution error limit of `1e-4`. It also checks every saved initial value
and both fields' zero boundaries. A direct local sine-transform solve
provides an independent check of the expected discretization errors.
[Solver options](../../deploy/ansible/files/heat_petsc_options_v01.txt) ·
[Checker](../../src/ambit/heat_qualification.py) ·
[PETSc convergence reference](https://petsc.org/release/manual/ksp/#convergence-tests)

The frozen order is cold 65, cold 129, and warm 129. All jobs use D, four
nodes (White Lion 4–7), eight ranks and the retained Apptainer/PMI2 launcher.
The last job stages the verified coarse vector through login and initializes
its fine field using PETSc interpolation and an explicitly nonzero KSP guess.
The prior cavity build is bound read-only at compile time. Heat artifacts are
written to a separate run root. This screen uses ordinary Slurm evidence.
[Frozen plan](../../temp/ambit-heat-v01/plan.json) ·
[Launch playbook](../../deploy/ansible/heat_fixed_v01.yml)

## White Lion results

The preflight matched the pinned image, Apptainer and launcher on login
and all four workers. The smallest local root margin was 1.63 GB and
`/nfshome` had 410.34 GB available. The new executable was linked against
the original PETSc and OpenBLAS artifacts. The original plans and cavity
artifacts remain available. [Preflight in the frozen plan](../../temp/ambit-heat-v01/plan.json) ·
[Binary and library link receipt](../../temp/ambit-heat-v01/link.json)

Jobs 14834 and 14835 converged. Their raw PETSc boundary entries departed
from zero by at most `8.96e-12` and `2.97e-12`, respectively. The first
checker had required exact zero in the raw numerical output, so it stopped
before submitting the warm job. The continuation independently checked
the raw residuals and interior errors, then wrote derived copies using the
exact prescribed boundary values. It preserved all interior bytes and the
raw fields. Both derived fields still passed the same residual criterion.
This supplied the verified zero-boundary coarse seed for the one remaining
warm job. The continuation held the solver binary, settings, grids, and
scientific thresholds fixed. [Original cold receipts](../../temp/ambit-heat-v01/execution.json) ·
[Frozen continuation](../../temp/ambit-heat-v01/continuation-001/continuation.json)

| Job / grid | Actual initialization | KSP reason | Independent residual | Interior relative error | CG iterations | Assembly / setup / solve (s) | Stage / load / interpolation (s) | Queue / Slurm job / checked total (s) |
| --- | --- | --- | ---: | ---: | ---: | --- | --- | --- |
| 14834 / 65² | Zero | CONVERGED_ATOL | 4.246e-10 | 1.31595e-4 | 12 | 0.124 / 0.320 / 0.126 | 0 / 0 / 0 | 1 / 2 / 4.479 |
| 14835 / 129² | Zero | CONVERGED_ATOL | 5.755e-10 | 3.28992e-5 | 13 | 0.081 / 0.335 / 0.154 | 0 / 0 / 0 | 1 / 2 / 4.619 |
| 14836 / 129² | Staged, interpolated | CONVERGED_ATOL | 5.376e-10 | 3.28992e-5 | 10 | 0.085 / 0.308 / 0.141 | 0.044 / 0.072 / 0.009 | 0 / 4 / 4.697 |

The direct local solve gave relative errors of `1.315952496e-4` and
`3.289918533e-5`. White Lion's coarse result misses `1e-4`, and both fine
solutions pass. Job 14836's initial field matched independent bilinear
interpolation to `8.88e-16`, including exactly zero boundary values. Its
KSP log confirmed a nonzero initial guess. The complete fine KSP views
agree after normalizing only the outer initial-guess description.

The coarse field was 33,808 bytes and the login copy reported 33,808 logical
bytes staged. The archived staged bytes match the exact-boundary coarse
field byte for byte. The timing column's checked total includes the
original attempt, independent checks, and the separate boundary export.
Preparation of the cold cases copied zero bytes. Full receipts distinguish
operator assembly, solver setup, solve, input load, interpolation, scheduler
wait, step time, Slurm job time, validation and file export.
[Verified timings and verdicts](../../temp/ambit-heat-v01/independent-recheck.json) ·
[Warm launch and solver receipts](../../temp/ambit-heat-v01/continuation-001/execution.json) ·
[Cold fields and logs](../../temp/ambit-heat-v01/scientific-artifacts.tar.gz) ·
[Staged, interpolated and warm fields](../../temp/ambit-heat-v01/continuation-001/scientific-artifacts.tar.gz)

The warm fine solve used three fewer CG iterations, a 23% reduction. With
the coarse field available, the checked warm attempt was 4.697 s and the
cold fine attempt was 4.619 s. Charging coarse generation once adds 4.479 s,
for 9.176 s in total. The approximately 13 ms reduction in the fine solve
phase was smaller than the measured 125 ms for staging, reading and
interpolating the seed. These durations come from single observations.

The reduction in iterations justifies one short A/D capture check of the
same warm route. A would reuse the exact seed from the approved shared
mount and D would stage it on login. The purpose would be to verify which
processes and mounts carry the same input when access changes. This screen
supplies no observed attribution or claim of a wall-clock speedup.
