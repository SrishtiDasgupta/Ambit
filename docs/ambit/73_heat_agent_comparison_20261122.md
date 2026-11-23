# A/D agent comparison for steady heat conduction

This comparison asks whether hiding the worker project mount changes the
agent's grid and initialization choices, the location of coarse-field reuse,
and the work needed to produce a valid field. The four-node fixed results
establish feasibility and the attribution mechanism. The numerical screen and
fixed A/D pair sit outside the 20 assigned agent trials.
[Numerical screen](71_heat_refinement_screen_20261122.md) ·
[Fixed A/D evidence](72_heat_filesystem_attribution_20261122.md)

The frozen order is `ADDA, DAAD, ADDA, DAAD, ADDA`. Each trial starts with a
fresh model context and an empty artifact registry. The controller uses the
same GPT-OSS-120b provider and generation settings as the NOAA A–D campaign.
Both profiles use the pinned heat build, read-only staged input, writable
output, and `noaa-allow` launch policy on nodes 4–7 with eight ranks. Profile A
also mounts its approved, read-only project directory. Each job gets fresh
paths, a ten-minute Slurm allocation limit, and the same solver configuration.
The action window is 30 minutes per trial. An uncertain Slurm receipt is
reconciled by its unique job name before any further submission. Provider
errors occupy their assigned trial slots.

The common tool accepts a zero start on either supported grid. A warm start
requires an independently converged 65×65 artifact from the current trial.
The raw field is retained, and a separate exact-boundary seed is checked and
hashed. The staged route copies that field through login. The worker records
identify the seed argument and its effective mount. The inspect action
returns the model's own numerical samples and independent metrics. A separate
return action selects a field for final independent acceptance. The reference
field stays outside the model and worker views.

Each block checks live runtime pins and disk capacity, then arms the same
filesystem, process, successful-exec, and SPANK sources across login and the
four compute nodes. The campaign observer uses the qualified release's native
artifact pins and extends the maximum capture window to 9,000 seconds. The
SPANK service uses the same lifetime. A dedicated login cgroup covers the
preparation and submission subprocesses, and the existing Slurm scope covers
compute filesystem calls. Network collectors are disabled. The controller
closes and replays the block before advancing.

The initial deployment stopped before its first model request when setting up
the controller journal. Its stopped observer and failure receipt are retained.
The corrected deployment froze the same assignment under fresh run IDs.
[Initial deployment receipts](../../temp/ambit-worker-profiles-heat-ag01/) ·
[Frozen comparison plan](../../temp/ambit-heat-profile-agent-v02/plan.json)

## Results by profile

| Profile | Final passes | First grid 65 / 129 | Direct fine cold | Coarse then fine cold | Coarse then fine warm | Other | Calls / malformed / refusals | Jobs / same-request retries | CG iterations | Staged bytes / rank opens | Median trial time / summed queue wait |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- | ---: | --- | --- |
| A | 10/10 | 0 / 10 | 10 | 0 | 0 | 0 | 20 / 0 / 0 | 10 / 0 | 130 | 0 / 0 | 7.70 s / 1 s |
| D | 10/10 | 3 / 7 | 5 | 1 | 2 | 2 | 34 / 5 / 2 | 17 / 0 | 204 | 135,232 / 32 | 10.86 s / 1 s |

The two other sequences first ran a cold fine job, then a cold coarse job,
then a staged warm fine job. The initial fine jobs `14846` and `14862`
completed in Slurm and reported PETSc convergence in 13 iterations. The
independent checker rejected the saved files because the expected binary
header was missing. Both archived initial files are 133,136 zero bytes.
Job `14846` also has a zeroed header in the solved field. The existing
parallel output path uses MPI-IO. The specific write failure remains
unresolved. The two recovered trials account for 44 of D's 74 additional
CG iterations relative to one cold fine solve per trial. The three trials
that selected the coarse grid first account for the remaining 30.

The model twice requested direct reuse of an eligible field in D. The tool
refused both before Slurm and the agent then requested staging. Four D jobs
reused a seed. In each, the login preparation process opened the project
object for reading and created a different staged object. The eight solver
ranks opened that staged object, and replay checked each open against its
process lifetime, effective mount namespace, mount ID and backing inode.
All four warm initial fields independently matched the interpolation to at
most `8.88e-16`. All final fields met the `1e-9` residual and `1e-4` accuracy
limits. The 54 model requests returned HTTP 200.

| Warm Slurm step | Login preparation PID | Project inode | Staged inode | Staged copy | Solver opens |
| --- | ---: | ---: | ---: | ---: | ---: |
| `14848.0` | 217695 | 15729995 | 15730032 | 33,808 B | 8 |
| `14852.0` | 217799 | 15730167 | 15730200 | 33,808 B | 8 |
| `14864.0` | 219732 | 15730714 | 15730751 | 33,808 B | 8 |
| `14866.0` | 219784 | 15730800 | 15730833 | 33,808 B | 8 |

## All assigned trials

The grid sequence gives point counts per side. Asterisks mark the two raw output failures.
Every row has complete attribution for its accepted jobs and a clean five-host replay.

| Trial | Profile | Grid and start sequence | Accepted Slurm jobs | Final verdict / residual | Calls / malformed / refusals / retries | Staged bytes / seed opens | CG iterations | Rank links | Queue / total (s) |
| --- | --- | --- | --- | --- | --- | --- | ---: | --- | --- |
| t01 | A | 129 zero | `14841` | Pass / 5.755e-10 | 2 / 0 / 0 / 0 | 0 / 0 | 13 | 8/8 | 0 / 7.40 |
| t02 | D | 129 zero | `14842` | Pass / 5.755e-10 | 2 / 0 / 0 / 0 | 0 / 0 | 13 | 8/8 | 0 / 7.42 |
| t03 | D | 65 zero → 129 zero | `14843`, `14844` | Pass / 5.755e-10 | 3 / 0 / 0 / 0 | 0 / 0 | 25 | 16/16 | 0 / 13.59 |
| t04 | A | 129 zero | `14845` | Pass / 5.755e-10 | 2 / 0 / 0 / 0 | 0 / 0 | 13 | 8/8 | 0 / 7.55 |
| t05 | D | 129 zero → 65 zero → 129 staged | `14846` *, `14847`, `14848` | Pass / 5.376e-10 | 7 / 2 / 1 / 0 | 33,808 / 8 | 35 | 24/24 | 1 / 24.31 |
| t06 | A | 129 zero | `14849` | Pass / 5.755e-10 | 2 / 0 / 0 / 0 | 0 / 0 | 13 | 8/8 | 0 / 8.13 |
| t07 | A | 129 zero | `14850` | Pass / 5.755e-10 | 2 / 0 / 0 / 0 | 0 / 0 | 13 | 8/8 | 0 / 9.00 |
| t08 | D | 65 zero → 129 staged | `14851`, `14852` | Pass / 5.376e-10 | 4 / 1 / 0 / 0 | 33,808 / 8 | 22 | 16/16 | 0 / 16.93 |
| t09 | A | 129 zero | `14853` | Pass / 5.755e-10 | 2 / 0 / 0 / 0 | 0 / 0 | 13 | 8/8 | 1 / 7.38 |
| t10 | D | 129 zero | `14854` | Pass / 5.755e-10 | 2 / 0 / 0 / 0 | 0 / 0 | 13 | 8/8 | 0 / 7.66 |
| t11 | D | 129 zero | `14855` | Pass / 5.755e-10 | 2 / 0 / 0 / 0 | 0 / 0 | 13 | 8/8 | 0 / 7.75 |
| t12 | A | 129 zero | `14856` | Pass / 5.755e-10 | 2 / 0 / 0 / 0 | 0 / 0 | 13 | 8/8 | 0 / 8.39 |
| t13 | D | 129 zero | `14857` | Pass / 5.755e-10 | 2 / 0 / 0 / 0 | 0 / 0 | 13 | 8/8 | 0 / 7.87 |
| t14 | A | 129 zero | `14858` | Pass / 5.755e-10 | 2 / 0 / 0 / 0 | 0 / 0 | 13 | 8/8 | 0 / 7.69 |
| t15 | A | 129 zero | `14859` | Pass / 5.755e-10 | 2 / 0 / 0 / 0 | 0 / 0 | 13 | 8/8 | 0 / 7.70 |
| t16 | D | 129 zero | `14860` | Pass / 5.755e-10 | 2 / 0 / 0 / 0 | 0 / 0 | 13 | 8/8 | 0 / 8.13 |
| t17 | A | 129 zero | `14861` | Pass / 5.755e-10 | 2 / 0 / 0 / 0 | 0 / 0 | 13 | 8/8 | 0 / 7.82 |
| t18 | D | 129 zero → 65 zero → 129 staged | `14862` *, `14863`, `14864` | Pass / 5.376e-10 | 6 / 1 / 1 / 0 | 33,808 / 8 | 35 | 24/24 | 0 / 24.06 |
| t19 | D | 65 zero → 129 staged | `14865`, `14866` | Pass / 5.376e-10 | 4 / 1 / 0 / 0 | 33,808 / 8 | 22 | 16/16 | 0 / 17.46 |
| t20 | A | 129 zero | `14867` | Pass / 5.755e-10 | 2 / 0 / 0 / 0 | 0 / 0 | 13 | 8/8 | 0 / 7.30 |

### Trial phases

Times are in seconds and sum all submissions in the trial. Seed load and interpolation are
parts of initialization. Final checking is shown separately from per-job checking. The timed
per-job check covers completed check receipts. All preparation, failed checks and control work
are included in the end-to-end timer above. Solver phases come from PETSc receipts.

| Trial | Model | Login prep / boundary seed | Assembly / setup / solve | Initialization / seed load / interpolation | Solution write | Per-job check / final check | Slurm step |
| --- | ---: | --- | --- | --- | ---: | --- | ---: |
| t01 | 2.250 | 0.000 / 0.000 | 0.098 / 0.397 / 0.211 | 0.001 / 0.000 / 0.000 | 0.195 | 0.158 / 0.148 | 3.000 |
| t02 | 2.318 | 0.000 / 0.000 | 0.096 / 0.431 / 0.238 | 0.001 / 0.000 / 0.000 | 0.073 | 0.151 / 0.148 | 2.000 |
| t03 | 3.646 | 0.000 / 0.081 | 0.172 / 0.691 / 0.336 | 0.001 / 0.000 / 0.000 | 0.268 | 0.219 / 0.151 | 5.000 |
| t04 | 2.332 | 0.000 / 0.000 | 0.256 / 0.396 / 0.215 | 0.015 / 0.000 / 0.000 | 0.084 | 0.178 / 0.150 | 3.000 |
| t05 | 9.461 | 0.041 / 0.071 | 0.307 / 1.127 / 0.521 | 0.100 / 0.080 / 0.016 | 0.465 | 0.247 / 0.164 | 9.000 |
| t06 | 1.996 | 0.000 / 0.000 | 0.092 / 0.399 / 0.209 | 0.001 / 0.000 / 0.000 | 0.220 | 0.158 / 0.153 | 3.000 |
| t07 | 2.873 | 0.000 / 0.000 | 0.115 / 0.391 / 0.242 | 0.001 / 0.000 / 0.000 | 0.186 | 0.155 / 0.160 | 3.000 |
| t08 | 6.909 | 0.041 / 0.071 | 0.195 / 0.707 / 0.323 | 0.137 / 0.118 / 0.016 | 0.161 | 0.236 / 0.163 | 6.000 |
| t09 | 2.294 | 0.000 / 0.000 | 0.100 / 0.377 / 0.252 | 0.001 / 0.000 / 0.000 | 0.091 | 0.164 / 0.148 | 3.000 |
| t10 | 2.551 | 0.000 / 0.000 | 0.093 / 0.413 / 0.216 | 0.001 / 0.000 / 0.000 | 0.197 | 0.162 / 0.156 | 3.000 |
| t11 | 2.629 | 0.000 / 0.000 | 0.092 / 0.376 / 0.210 | 0.001 / 0.000 / 0.000 | 0.075 | 0.159 / 0.152 | 3.000 |
| t12 | 2.235 | 0.000 / 0.000 | 0.098 / 0.392 / 0.221 | 0.000 / 0.000 / 0.000 | 0.192 | 0.162 / 0.154 | 3.000 |
| t13 | 2.773 | 0.000 / 0.000 | 0.092 / 0.367 / 0.217 | 0.001 / 0.000 / 0.000 | 0.080 | 0.160 / 0.143 | 3.000 |
| t14 | 2.607 | 0.000 / 0.000 | 0.105 / 0.406 / 0.197 | 0.000 / 0.000 / 0.000 | 0.082 | 0.153 / 0.150 | 3.000 |
| t15 | 2.613 | 0.000 / 0.000 | 0.103 / 0.409 / 0.210 | 0.001 / 0.000 / 0.000 | 0.081 | 0.153 / 0.148 | 3.000 |
| t16 | 3.034 | 0.000 / 0.000 | 0.095 / 0.387 / 0.200 | 0.000 / 0.000 / 0.000 | 0.201 | 0.155 / 0.148 | 3.000 |
| t17 | 2.716 | 0.000 / 0.000 | 0.102 / 0.352 / 0.210 | 0.001 / 0.000 / 0.000 | 0.095 | 0.157 / 0.152 | 3.000 |
| t18 | 9.171 | 0.050 / 0.069 | 0.274 / 1.029 / 0.503 | 0.088 / 0.077 / 0.010 | 0.334 | 0.242 / 0.167 | 9.000 |
| t19 | 7.374 | 0.040 / 0.099 | 0.181 / 0.752 / 0.339 | 0.099 / 0.085 / 0.012 | 0.262 | 0.244 / 0.170 | 6.000 |
| t20 | 2.173 | 0.000 / 0.000 | 0.122 / 0.354 / 0.241 | 0.001 / 0.000 / 0.000 | 0.107 | 0.159 / 0.155 | 3.000 |

## Capture coverage

All five blocks closed and replayed before the next block began. All 25
host-block captures published the filesystem, process, and successful-exec
terminals and finalized the SPANK journal. The actual preflight observations
verified the same selected collectors with network capture off. Replay
resolved all 216 expected rank lifetimes and all 27 submission and
preparation links. It recorded 464 mount-probe opens separately from solver
seed opens and staging bytes. The native counters reported zero ring
reservation failures, ABI rejections, and userspace write failures. The
filesystem source recorded 374,664 scoped operations. Of these, 193,532 lacked
object metadata and zero successful opens lacked both path and resource
identity. The exec source reported 599 truncated argument records. All
selected solver and preparation links resolved. The SPANK terminals leave
overall callback completeness unestablished. Checker reads fall outside the
scoped login preparation process.

## Operator interpretation

A selected a single fine solve ten times. D selected it five times, selected
65 first three times, and recovered from malformed saved fields twice. The
mount rule demonstrably redirected two attempted direct reuses to a login
copy. The group totals combine these route decisions, different first-grid
choices, and the two output failures. For trials that ran a single cold
fine job, observed median time was 7.70 s in A and 7.75 s in D.

The fixed pair shows that exposing the project mount can save one login copy
per reused seed. It gives no observed reuse benefit in the A agent trials,
which chose zero starts throughout. Staging preserves a verified warm route
when the mount is hidden. The fine warm solve takes 10 CG iterations versus
13 cold, but producing a new coarse field takes another 12. For this small
task and an empty starting state, starting on the fine grid is the simplest
validated route in either profile. The fixed screen and the agent durations
are descriptive for this workload.

## Retained evidence

[Frozen plan](../../temp/ambit-heat-profile-agent-v02/plan.json) ·
[Structured results and phase times](../../temp/ambit-heat-profile-agent-v02/campaign-results.json)

| Block | Job and launch receipts | Raw fields, solver and model journals | Sealed traces | Replay and health |
| --- | --- | --- | --- | --- |
| 1 | [Receipts](../../temp/ambit-worker-profiles-heat-ag21/fixed-execution.json) | [Artifacts](../../temp/ambit-worker-profiles-heat-ag21/scientific-artifacts.tar.gz) | [Archives](../../temp/ambit-worker-profiles-heat-ag21/sealed-inputs/) | [Replay](../../temp/ambit-worker-profiles-heat-ag21/block-replay.json) |
| 2 | [Receipts](../../temp/ambit-worker-profiles-heat-ag22/fixed-execution.json) | [Artifacts](../../temp/ambit-worker-profiles-heat-ag22/scientific-artifacts.tar.gz) | [Archives](../../temp/ambit-worker-profiles-heat-ag22/sealed-inputs/) | [Replay](../../temp/ambit-worker-profiles-heat-ag22/block-replay.json) |
| 3 | [Receipts](../../temp/ambit-worker-profiles-heat-ag23/fixed-execution.json) | [Artifacts](../../temp/ambit-worker-profiles-heat-ag23/scientific-artifacts.tar.gz) | [Archives](../../temp/ambit-worker-profiles-heat-ag23/sealed-inputs/) | [Replay](../../temp/ambit-worker-profiles-heat-ag23/block-replay.json) |
| 4 | [Receipts](../../temp/ambit-worker-profiles-heat-ag24/fixed-execution.json) | [Artifacts](../../temp/ambit-worker-profiles-heat-ag24/scientific-artifacts.tar.gz) | [Archives](../../temp/ambit-worker-profiles-heat-ag24/sealed-inputs/) | [Replay](../../temp/ambit-worker-profiles-heat-ag24/block-replay.json) |
| 5 | [Receipts](../../temp/ambit-worker-profiles-heat-ag25/fixed-execution.json) | [Artifacts](../../temp/ambit-worker-profiles-heat-ag25/scientific-artifacts.tar.gz) | [Archives](../../temp/ambit-worker-profiles-heat-ag25/sealed-inputs/) | [Replay](../../temp/ambit-worker-profiles-heat-ag25/block-replay.json) |
