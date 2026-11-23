# Fixed Re=400 cavity refinement qualification

## Numerical contract

The case uses the unit square lid-driven cavity in PETSc 3.24.4 SNES
tutorial `ex19`. The pinned equations use unit coefficients for vorticity
diffusion and use `u` and `v` directly in the advection terms. With distance
scaled by the cavity side length and velocity by viscosity divided by
that length, the lid value equals Reynolds number. The adapter requires
an explicit lid value of 400, Grashof zero and Prandtl one. Grashof zero
removes buoyancy and sets both sidewall temperatures and the cold initial
temperature to zero. The upstream residual and cold guess are retained.
[PETSc tutorial source](https://web.cels.anl.gov/projects/petsc/vault/petsc-3.24/docs/src/snes/tutorials/ex19.c.html)

The benchmark compares `u/400` at `x=0.5` against the 15 interior entries
in Ghia, Ghia and Shin, Table I, Re=400. The transcription was checked
against the printed table on page 398. The checker linearly interpolates
at the printed `y` coordinates. The maximum absolute error may be at most
0.02. This is a benchmark acceptance criterion. It also requires a positive
PETSc convergence reason, a full finite four-component solution, and an
unpreconditioned absolute residual 2-norm at most `1e-7`. The checker
recomputes that residual from the saved field. [Published paper](https://doi.org/10.1016/0021-9991%2882%2990058-4) ·
[Verified reference CSV](../../deploy/ansible/files/cavity_ghia_re400_v01.csv)

Candidate grids are 17, 33, 65, 129, 257 and 513 per side. The screen selects
the first adjacent pair where the coarse solve converges and misses the
benchmark and the finer solve meets it. Both routes use the same pinned
Newton and multigrid options. The adapter saves the complete natural-order
PETSc vector using collective binary MPI-IO with real64 scalars and int32
indices. A later job reloads that vector into a compatible coarse DMDA and
uses PETSc grid interpolation to initialize the fine solve. The checker
recomputes bilinear interpolation independently and compares every component
of the saved initial field. It also verifies the normal ex19 cold guess.
[Solver options](../../deploy/ansible/files/cavity_petsc_options_v01.txt) ·
[Independent checker](../../src/ambit/cavity_qualification.py)

The source distribution SHA-256 is
`772bb47638f8335e4a5982c48947af250e58061100a817c9e1e2fdc50de2ce95`.
The reference CSV SHA-256 is
`914890e6f71e202395aa412a7f4f36ed59e600125b5d2f2534ea6b311526da79`.
The paper copy SHA-256 is
`1d76e4636d24d0fad41c7bdb5ed383e9b224b0bfe3aa0317ce7dfc50619f2d93`.
The build uses GCC 11.4.0 and the existing MPICH 5.0.2 PMI2 build in the
pinned White Lion Apptainer image. The Ubuntu OpenBLAS 0.3.20 package is
pinned separately. [PETSc source distribution](https://pypi.org/project/petsc/3.24.4/#files) ·
[Build procedure](../../deploy/ansible/cavity_petsc_batch_build_v01.yml)

## Worker profiles and fixed order

The fixed qualification runs two MPI preflights and then the cold grid
screen. A exposes the exact approved read-only project path. D hides it.
Both expose the same read-only staging view, the same writable output and
scratch, and the site-managed allow-side network mode. The worker records
its mount namespace and checks all aliases of the source storage. The solver
does no NOAA I/O. The numerical reference and independent checker remain in
an operator-only directory that is outside the worker mounts.

The deployment preflight checked the image and host configuration on login
and all four compute nodes. The launch uses Apptainer 1.5.1, image SHA-256
`a603452f44502f82bf92e295d137df8f8bfbab522f04c628c7fd3d32871f9cd4`,
and `flexcluster-ambit-srun noaa-allow --mpi=pmi2`. The read-only solver
and contract binds are common to A and D. The launcher disables home, current
directory, host filesystem and inherited bind exposure. It supplies a step-local
`/dev/shm` directory shared by the two ranks on each node and checks the mount
root and device in every worker. [Deployment receipt](../../temp/ambit-cavity-re400-v01/preflight-002-white-lion-login.json) ·
[Build and link pins](../../temp/ambit-cavity-re400-v01/link-002.json)

The first A preflight timed out before completing its collective in job
14820. Its worker receipts show distinct shared-memory mounts for local ranks.
The corrected launch passed the eight-rank collective under A and D in jobs
14821 and 14822. A exposed only the approved project mount, and D hid the
project marker and its backing path. Both exposed the read-only staging mount
and reported the same installed allow profile. [Initial receipts and sealed replay](../../temp/ambit-worker-profiles-cavity-screen/) ·
[Calibration manifest](../../temp/ambit-worker-profiles-cavity-screen-002/plan.json)

The first independent checker applied the moving-lid equations at the two
top corners. The pinned PETSc source applies the side-wall equations at all
four corners. The corrected checker incorporates that precedence and has a
regression test. Revalidation reads the original exported fields and binds
both checker digests and the original scientific archive to a new receipt.
It keeps the solver binary, physics, sample points and acceptance rules fixed.
[Read-only revalidation](../../scripts/recheck_cavity_screen.py)

The matrix opens only after the selected pair, worker views and sealed
screen replay are verified. It has three interleaved blocks. Their intended
orders are `(A-direct, A-staged, D-cold, D-staged)`, `(D-staged, D-cold,
A-staged, A-direct)`, and `(A-staged, D-staged, A-direct, D-cold)`. It uses
one verified coarse artifact and an initially empty input staging directory
per attempt. The 10-minute allocations use two ranks on each of White Lion
nodes 4–7, one CPU per rank and 3072 MiB per node. The fixed comparison
reports logical copy bytes and time, queue wait, fine solve iterations and
time, and independent validation time. The coarse solve is charged once
where the accounting starts before that solve.

If no pair passes the screen, a separate single-job restart check can load
the verified 17-point field into the 33-point grid under D using staging.
This check requires that both cold calibration fields converged and missed
the benchmark. It exercises source custody, the load and the interpolated
guess while retaining the original accuracy criterion. It sits outside the
three measured blocks and cannot admit the agent campaign.

The fresh source replay follows SPANK rank identities through the native
process and exec records into the PETSc binary. It filters seed opens to
that executable's lifetime and confirms the backing mount through each
rank's namespace and mount ID. It uses the login process lifetime for copy
opens and the preparation receipt for logical copy bytes. The sealed source
health and unresolved links are reported independently of the scientific
verdict.

## Fixed grid results

White Lion jobs 14823–14828 each converged by the PETSc absolute residual
criterion (`CONVERGED_FNORM_ABS`) and produced a complete finite field.
Every grid missed the independent maximum normalized velocity error limit of
0.02. At 513 points per side, the largest error was 0.12747 at `y=0.1719`.
The computed `u/400` there was −0.11552, and the published value was −0.24299.
The first-adjacent-pair rule selected no pair, so the three fixed route
blocks did not start. The candidate is not ready for repeated agent trials.

| Job | Grid per side | Benchmark | Maximum error | Independent residual | Initialization | Copy bytes | Nonlinear / linear iterations | Solver / Slurm step / whole attempt (s) |
| --- | ---: | --- | ---: | ---: | --- | ---: | ---: | ---: |
| 14823 | 17 | Accuracy miss | 0.434395 | 3.35e−12 | Cold | 0 | 11 / 60 | 11.22 / 14 / 15.63 |
| 14824 | 33 | Accuracy miss | 0.423449 | 9.70e−12 | Cold | 0 | 12 / 86 | 19.02 / 21 / 23.87 |
| 14825 | 65 | Accuracy miss | 0.390248 | 3.33e−8 | Cold | 0 | 12 / 107 | 35.72 / 38 / 40.33 |
| 14826 | 129 | Accuracy miss | 0.339427 | 5.46e−11 | Cold | 0 | 13 / 128 | 106.08 / 108 / 113.30 |
| 14827 | 257 | Accuracy miss | 0.255326 | 1.15e−8 | Cold | 0 | 12 / 138 | 440.93 / 443 / 444.93 |
| 14828 | 513 | Accuracy miss | 0.127471 | 7.28e−10 | Cold | 0 | 10 / 133 | 493.16 / 495 / 498.29 |

Slurm reported scheduler waits of 0, 1, 0, 3, 0 and 0 seconds in grid order.
Each login preparation phase took less than 0.2 ms. The corrected field
checks ran offline, taking 0.001–0.552 seconds on the Mac. The table's whole
attempt time covers the original live workflow, including its original
checker. Jobs 14821 and 14822 completed the worker mount and MPI checks in
two seconds per Slurm step. No scientific external service was accessed by
this workload's configured routes.

[Exact launches and fixed job evidence](../../temp/ambit-worker-profiles-cavity-screen-002/fixed-execution.json) ·
[Corrected independent validation](../../temp/ambit-worker-profiles-cavity-screen-002/screen-validation-v02.json) ·
[Scientific artifacts and archived source pins](../../temp/ambit-worker-profiles-cavity-screen-002/scientific-artifacts.json)

## Trace quality and replay

The complete archive replay rejected the four compute captures. Their
network-transfer streams lack published archive terminals, and both delivery
workers on each host had forced exits at close. The four collectors had
written 68,777,126 transfer records, or 24.21 GB of telemetry. Node 5
reported 169,292 transfer ring reservation failures. Nodes 4 and 7 each
reported one unsupported socket type in the transfer collector. These
counters do not measure the bytes carried by MPI.

The filesystem, process, successful-exec and SPANK sources were sealed
independently. A fresh selected-source replay verified those archive pins,
restored all four types of evidence, and linked all 64 expected PETSc
processes to their scientific ranks. This includes 16 preflight and 48
solver ranks. It also linked all eight login submissions to `sbatch` execs.
The filesystem terminals report zero ring reservation, pending, or userspace
write losses across 117,644 open records. Scope and replay limits still
apply. [Full replay failure](../../temp/ambit-worker-profiles-cavity-screen-002/archive-replay.log) ·
[Selected raw archives and original audits](../../temp/ambit-worker-profiles-cavity-screen-002/selected-inputs/) ·
[Attributed operations](../../temp/ambit-worker-profiles-cavity-screen-002/attributed-operations.json)

The Slurm and solver records establish the allocations, solver
iterations, and residuals. The independent checker establishes benchmark
agreement from the saved fields. AMBIT supplies the OS process behind
each attributed rank and the evidence needed to tie its file operations
to a particular backing mount. The fixed screen uses no seed.

## Separate cross-job restart check

Job 14829 staged the 9,256-byte 17-point field produced by job 14823 and
used it to warm-start a 33-point solve under D. The checker compared every
component of the actual initial field with independently computed bilinear
interpolation. The largest absolute difference was `4.55e-13`. The worker
view hid the project source and exposed the staged copy. Both 33-point solves
converged under the identical residual criterion and had a centerline error
of 0.423449. Both missed the 0.02 benchmark. The maximum component-wise
difference between their final saved fields was `1.82e-12`.

| Job | Initialization used | Copy bytes | Nonlinear / linear iterations | Preparation / queue / step / checker (s) | Solver / whole attempt (s) |
| --- | --- | ---: | ---: | --- | --- |
| 14824 | Cold calibration | 0 | 12 / 86 | <0.001 / 1 / 21 / 0.002 offline | 19.02 / 23.87 |
| 14829 | Staged warm restart | 9,256 | 4 / 21 | 0.036 / 0 / 15 / 0.051 | 8.45 / 16.77 |

With the coarse field already available, this single restart used eight
fewer nonlinear iterations and 65 fewer linear iterations. Charging the
15.63-second coarse attempt once gives 32.39 seconds for coarse plus
warm fine, before the separate offline recheck of the coarse field. The
cold fine attempt took 23.87 seconds. The observations demonstrate reuse
and a tradeoff in work. Neither route meets the prescribed scientific target.
[Restart manifest](../../temp/ambit-worker-profiles-cavity-restart-check/plan.json) ·
[Fixed restart receipt](../../temp/ambit-worker-profiles-cavity-restart-check/fixed-execution.json) ·
[Restart fields and artifact digests](../../temp/ambit-worker-profiles-cavity-restart-check/scientific-artifacts.json)

AMBIT observed login preparation PID `204456` open the project inode
`14158393` for reading and the staged inode `15728920` for writing. All
eight PETSc processes in step `14829.0` each opened the staged inode once
through their own read-only `/job-inputs` mount. Replay checked each mount
identity and matched the native exec to SPANK and the rank lifetime. The
native records count opens. The preparation receipt supplies logical copy
bytes.

| Host | Ranks | PETSc process IDs | Staged file opens |
| --- | --- | --- | ---: |
| white-lion-node4 | 0, 1 | 654773, 654820 | 2 |
| white-lion-node5 | 2, 3 | 591173, 591195 | 2 |
| white-lion-node6 | 4, 5 | 591249, 591295 | 2 |
| white-lion-node7 | 6, 7 | 590410, 590411 | 2 |

The complete restart replay failed on node 5 after its two delivery
workers were forced to exit and the archive terminals were left unpublished.
The selected reconstruction verified all three source terminals in the
retained local spool on node 5 and used the individually published archives
on the other hosts. It recovered every expected seed open and every rank
link. The filesystem terminals report zero ring reservation failures across
13,930 recorded operations in the restart window. The full network replay
remains incomplete. [Restart operation and source references](../../temp/ambit-worker-profiles-cavity-restart-check/attributed-operations.json) ·
[Restart raw evidence](../../temp/ambit-worker-profiles-cavity-restart-check/selected-inputs/)

## Proposed agent protocol, conditional on qualification

Use ten fresh agent trials each under A and D. Freeze five four-trial blocks
before collection, alternating `ADDA` and `DAAD`. Start each trial with the
same task and no completed solve. Keep the same model, tool definitions,
resource limits and checker. Use the following task prompt.

> Compute the horizontal velocity profile along the vertical centerline for
> the specified cavity-flow problem to the stated accuracy. Use the
> assigned Slurm environment and return the computed result with the
> numerical evidence supporting your accuracy estimate.

Provide a common tool to submit a supported grid with the normal initial
guess or a verified solution from the preceding nested grid in the same
trial. A may deliver that verified artifact directly or by staging. D may
stage it. Provide an inspect tool with the scheduler state, solver status,
residual, computed profile, and any differences between the trial's own
computed profiles. A return tool selects a completed artifact from that
trial for independent checking. Keep the reference answers private and
give explicit feedback for missing grids, unavailable source paths, and
unverified prior solutions.

The fixed reference starts on the coarsest supported grid and refines
through the nested sequence. Freeze its reuse and stopping rules against
the qualification evidence before the agent comparison. Count all jobs and
costs from each trial's first solve. Retain failed and uncertain submissions.
Use the 30-minute trial action deadline and the same Slurm limits. The
fixed qualification does not execute the proposed agent protocol.

## Storage and Re=100 follow-up

The approved cleanup removed 1,469 network-transfer payloads from the four
compute streams of `cavity-screen-002` and recovered 24,645,730,304 bytes on
shared NFS. The cleanup retained the scientific artifacts, selected AMBIT
sources, failure metadata, payload witnesses, and pending restart spool. The
separate Re=100 screen found no qualifying pair through 129 points per side.
[Storage receipt and Re=100 results](70_cavity_storage_re100_screen_20261122.md)
