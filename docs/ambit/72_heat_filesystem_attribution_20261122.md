# Fixed A/D heat filesystem attribution

The revised Hermes seeded controls have a separate A–D qualification. The historical pair below used automatic staging. [Five fixed Hermes jobs](84_seeded_heat_qualification.md)

Use the qualified heat binary, revised independent checker, options, image,
and launcher from the numerical screen. Compare A direct and D staged on
the same four nodes, with two ranks per node. Each case starts with the
verified 33,808-byte coarse field derived from job 14834 in a fresh project
directory. Each job input directory starts without a seed. The worker
checks the allowed project and staged mount views and their aliases using
separate marker files. Both jobs use the `noaa-allow` launcher setting.
The pinned PETSc output reports `staged-warm` for
both warm routes. The launch argument, mount namespace, and native seed
open identify the actual read route.

The scoped continuous observer release selects `filesystem-attribution-v1`.
It records native process lifetimes, successful execs, scoped filesystem
operations, and the existing authenticated SPANK notice service. The three
network collectors are disabled for this profile. The process and exec
capture scopes are unchanged. Filesystem capture follows the dedicated
login preparation cgroup and descendants of the scheduler's compute scope.
The two cases use the same active observer release and subprocess scopes.

The heat pair is gated on a separate probe job, with the same scheduler
placement and launcher. The probe opens a known payload once per rank.
The control must show actual collector startup, clean stop, publication
of every selected archive terminal, valid replay on all five hosts, and a
native join for all eight probe opens. The control submits no heat solve.
Locally sealed evidence includes host and PID lifetimes, mount namespace
and mount identity, opening ordinal, backing inode, and source digest.

Control job 14837 completed, and every selected archive terminal was
published. Node 7 required a forced delivery worker stop and did not pass
the clean-stop gate. The first stage was retired for this check before
scientific submission. The second release keeps the source selection and
scope logic, with a fresh spool and archive, one delivery worker per host,
and a 30-second worker stop allowance. [Control attempt receipts](../../temp/ambit-worker-profiles-heat-ctl-001/) ·
[Frozen second-stage pair](../../temp/ambit-worker-profiles-heat-002/plan.json)

The second control, job 14838.0, resolved all eight known probe opens to
their rank processes. All five hosts stopped cleanly, published the three
native stream terminals, and finalized the SPANK journals. The live
preflight verified the actual collector set on each host. The archived
inputs replayed successfully on all five hosts. [Second control verdict](../../temp/ambit-worker-profiles-heat-ctl-002/qualification.json)

## Fixed pair results

| Route | Slurm step | Independent result | Solver seed opens | Login staging |
| --- | --- | --- | --- | --- |
| A direct | 14839.0 | Pass. Relative residual 5.376344e-10 and relative error 3.289918e-5. | 8/8 ranks opened `/shared-project/seed.petsc`, backing inode 15729484. | PID 214671, 0 bytes and no copy opens. |
| D staged | 14840.0 | Pass. Relative residual 5.376347e-10 and relative error 3.289918e-5. | 8/8 ranks opened `/job-inputs/seed.petsc`, backing inode 15729666. | PID 214692 opened the project object for read and the staged object for write. The preparation receipt reports 33,808 logical bytes copied. |

Both jobs ran 10 CG iterations and reported `CONVERGED_ATOL` and
`staged-warm`. In both raw initial fields, the maximum difference from
independent interpolation was 8.88e-16 and the initial boundary departure
was zero. Both raw solved fields had maximum boundary departure of
1.99e-12. The measured route times were 4.54 s and 4.56 s. This single
pair provides descriptive timing.

The two project names were hard links to the same verified coarse object.
Slurm acceptance and accounting recorded 14839.0 and 14840.0 with eight
ranks each. On login, native successful-exec records bind the matching
`sbatch` calls to the preparation lifetimes. AMBIT binds each seed open to
a SPANK-authenticated rank and solver exec within the process lifetime.
For every open, replay checks the mount namespace and mount ID against the
live worker receipt and the backing inode against the trusted file receipt.
D's mount table showed no alias for its approved project directory.

The mount probes made 24 separate file-open attempts per job. In A, 16
marker opens succeeded and eight host-path checks returned `ENOENT`. In D,
eight staged marker opens succeeded and 16 project-marker checks across
the container and host paths returned `ENOENT`. The independent checker
ran outside the scoped login preparation process. The staging count comes
from actual preparation copy bytes and excludes probes and checker reads.

All five hosts closed and replayed the filesystem, process and
successful-exec streams. SPANK finalized all five journals and supplied
all 16 expected rank anchors. Its terminal leaves overall callback
delivery completeness unestablished. Native counters reported zero ring
reservation failures, ABI rejections, and userspace write failures. Of
27,833 scoped filesystem records, 14,333 lacked object metadata and none
were unresolved successful opens. The successful-exec source reported 47
truncated argument records. All selected preparation, probe, and solver
links resolved. Coverage is limited to the active sources and their scopes.

[Frozen plan and pins](../../temp/ambit-worker-profiles-heat-002/plan.json) ·
[Launch, mount, Slurm and checker receipts](../../temp/ambit-worker-profiles-heat-002/fixed-execution.json) ·
[Raw scientific artifacts](../../temp/ambit-worker-profiles-heat-002/scientific-artifacts.tar.gz) ·
[Five sealed trace archives](../../temp/ambit-worker-profiles-heat-002/sealed-inputs/) ·
[Replayed operations and source health](../../temp/ambit-worker-profiles-heat-002/attributed-operations.json)
