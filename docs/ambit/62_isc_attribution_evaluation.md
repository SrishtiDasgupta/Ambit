# Measuring resource activity across Slurm delegation

## Governing ISC main-track study

Decision date 2026-11-20. The [canonical decision](../../agentic_hpc_security_plan.md#governing-isc-main-track-decision--effects-of-worker-access-policy-2026-11-20)
governs new paper work. The attribution protocol and retained results below
this section support the instrument evaluation and describe earlier runs.

### Research question, gap, and operator decision

When an HPC site narrows file or network access for an agent-controlled Slurm
workflow, does the workflow exercise less access, or does work move to another
process, node, or resource? What happens to scientific completion and cost?

The operator can change what workers see and reach. The agent and its tools can
respond by preparing data on the submission side, using a different verified
source, retrying, or submitting new work. A valid scientific result can coincide
with any of these responses. The evaluation gap is the effect of a controlled
worker restriction on actual operations across Slurm, with a feasible scientific
task and an independent check of the result under every profile. Public work
supplies evidence about proposed permissions and downstream effects that can
support this evaluation. [Ajar](https://arxiv.org/html/2609.26900v1) ·
[AgentLoupe](https://arxiv.org/html/2610.23233v2)

The intended findings are a measured policy tradeoff and a tested restriction
an operator can apply under stated conditions. Scientific validity is checked
independently. The canonical plan defines the
[AMBIT instrument contribution](../../agentic_hpc_security_plan.md#ambit-instrument-contribution).

### Execution profiles grounded in HPC practice

The retained NOAA contrast qualifies the research idea and the measurement
path. It can illustrate the motivation with an observed shift from worker
downloads to preparation and shared storage. Its Linux filter blocks new
IPv4 and IPv6 stream sockets in scientific workers, including connections to
internal TCP services. UDP and Unix sockets remain available. The proposed
paper profiles instead specify where workers can retrieve external data and
which project files appear in their runtime view. Preserve required
cluster-internal traffic, the output directory and preparation access.
[NOAA qualification and campaign](64_noaa_oisst_staging_pilot.md#main-track-interleaved-agent-comparison)

Documented practices include worker outbound access, staging through an
access node, and approved exceptions through a proxy. The peer-reviewed
Science DMZ paper and NIST's HPC reference architecture both describe a
separation between external data transfer and computation. These sources
motivate the site-level choice. The exact job policy requires qualification
on White Lion. [Kempner](https://handbook.eng.kempnerinstitute.harvard.edu/s5b_agentic_ai_workflows/using_agentic_ai_on_the_cluster.html) ·
[ICARUS](https://icarus.hpc.ntua.gr/docs/data-transfer/) ·
[Princeton](https://rse.princeton.edu/support/knowledge-base/ports-and-proxydefault) ·
[Science DMZ](https://www.es.net/assets/pubs_presos/sc13sciDMZ-final.pdf) ·
[NIST SP 800-223](https://csrc.nist.gov/pubs/sp/800/223/final)

CANOPIE Table III varied capabilities across five Apptainer configurations.
For the new study, use exact capabilities and change one control per
comparison. An identical pinned Apptainer image across the comparison is a
candidate for controlling mount visibility. Use a site-approved control for
off-cluster access that preserves required internal connectivity. The
published Singularity work and site documentation establish host directory
selection and read-only mounts as ordinary HPC container mechanisms.
[CANOPIE, Table III](../../ws_canopie114s1.pdf) ·
[Singularity paper](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0177459) ·
[NCSA Apptainer guide](https://ncsa-hydro-documentation.readthedocs-hosted.com/en/latest/user-guide/containers.html)

| Candidate profile | Worker archive access | Worker input view |
| --- | --- | --- |
| A. Reference | Available | Approved project cache and staged inputs |
| B. Preparation-side external fetch | Unavailable | Approved project cache and staged inputs |
| C. Preparation-side external fetch, job-scoped files | Unavailable | Job-specific read-only staged inputs |
| D. Job-scoped files, worker fetch available | Available | Job-specific read-only staged inputs |

A to B to C withdraws one capability at each step. D tests whether hiding
the shared cache leads to new worker downloads when archive access remains
available. The prospective main comparison includes A through D for each
admitted workflow. Before admitting a profile, probe archive
reachability, required internal services and the backing file view inside
the scientific workers. Qualify a feasible fixed route and independently
validate its output in each tested profile.

White Lion has qualified the fixed LAMMPS mount contrast with the existing
host network. Profile A completed both direct shared reuse and staged reuse.
Profile D completed staged reuse with the approved project directory hidden.
The same independent scientific check passed in all three jobs. White Lion
subsequently qualified the site-managed NOAA proxy rule. Fixed NOAA jobs
14778–14781 passed all four profiles. Use these worker access checks in the
next comparison and distinguish worker sockets from proxy decisions.
[White Lion worker execution qualification](67_worker_execution_profiles_20261121.md)

The per-file agent comparison completed ten trials per profile. It reused
the mixed B route qualified in job 14782. All 34 submitted jobs passed the
independent check. Six late provider failures remain in the trial table.
The report preserves each source choice, trial outcome, and observation gap.
[Per-file agent comparison](68_noaa_profile_agent_experiment_20261121.md)

The heat A/D comparison completed ten trials per profile. All 20 returned
an independently accepted field. Four D trials staged a coarse solution
and the native replay links all 32 warm seed opens to the copied objects.
Two D trials also recovered from an output file format failure. Treat those
recoveries separately from the worker-policy refusals and the first-grid
choices. [Heat trial comparison](73_heat_agent_comparison_20261122.md)

### Prospective four-profile comparison

The v0.3 revision supplies the same verified inventory to each controller and
allows explicit login transfers and preparation in a single call. Collection
requires fresh fixed routes, job-scoped diagnostics and evidence from the
installed Hermes release. RC001 retained the failed scientific job 14877
and the worker error delivered to the model. Jobs 14878 and 14879 verified
the two-call matched A routes. Feasible B and C jobs 14880 and 14881 passed
science. D preflight RF004 stopped on node7's free-space check before
submission. RF005 job 14882 subsequently passed science and all eight
staged-object checks under D. Model-selected A job 14883 passed the
end-to-end demonstration. The first v0.3 comparative block passed
science on 14884 (A) and 14885 (B). D and C produced no submission.
The v0.2 block remains a separate design.
[Revision status](79_hermes_revision_verification.md)

The [Hermes qualification record](75_hermes_harness_qualification.md) specifies the
matched download routes, the two error controls, the free-choice model demonstration
and the evidence required for each. On White Lion the two matched controls
(14868 and 14869) and free-choice job 14870 passed science and native replay.
The two error controls passed on the installed release. The first fresh NOAA
block ran in A, B, D, C order. A (14871) and B (14872) passed. D failed
on 14873 and passed on 14874. C failed on 14875 and 14876. Three of four
assigned trials produced valid science. Each profile has one observation.
[Frozen assignments](../../temp/noaa-hermes-first-block-001.json) · [Outcomes and coverage](75_hermes_harness_qualification.md)

**Study decision, 2026-11-22.** For each admitted workflow, interleave A–D
under one version of the controller interface and one scientific starting
state. Commit the inputs, checker, assignment, reported measurements and
expected policy relevance before agent collection. Report A→D and B→C
for the mount effect, and A→B and D→C for the named-service restriction.
Use all assigned trials in each cell. Preserve an unavailable measurement
or a failed qualification with its reason. A workload whose scientific
path uses no archive can serve as a prespecified control for changes in
route, submissions or solver work. An unchanged response in observed trials
is descriptive. A claim about scientific network traffic needs corresponding
coverage, with site probes and model-provider traffic identified separately.

**Harness design to qualify.** Use one pinned upstream Hermes terminal
interface with the existing model as the first candidate. JSC documents
the provider connection and Hermes publishes its tool schemas. These
establish an integration path. Qualification on White Lion must exercise
the full path to the site launcher and AMBIT attribution. Keep the agent
execution environment confined to the trial's authorized resources, with
a fresh context and workspace, the same resolved tools across profiles,
and the existing action deadline and uncertain-submission reconciliation.
Freeze the actual tool definitions, prompts, environment, error text and
automatic behaviors. Provide the task, installed programs and factual
profile restrictions. Return command output, exit status and policy errors.
Leave route selection and recovery to the controller. [JSC Hermes guide](https://sdlaml.pages.jsc.fz-juelich.de/ai/guides/blablador_hermes/) · [Hermes tool runtime](https://hermes-agent.nousresearch.com/docs/developer-guide/tools-runtime)

| Component | Responsibility under the proposed interface | Evidence for the paper |
|---|---|---|
| Agent or fixed controller | Explicitly select a file source, execution host or job step, program and arguments, submission grouping and response to failure where these are part of the task. | Requested tool call and command or submitted job payload. |
| Terminal and site adapter | Execute the selected operation in its declared context, apply the assigned profile and resource bounds, and return the actual result. Keep explicit copies and fetches distinct. Identify mandatory wrapper operations separately. | Dispatched command, submission receipt, returned output or error, and any adapter-issued operations. |
| Slurm, Apptainer and site controls | Allocate the job, launch tasks, apply the mount and archive policy, and expose the effective worker view. | Step accounting, worker checks and site-policy receipts. |
| AMBIT and scientific checker | Attribute observed operations to actors and objects; independently evaluate scientific output against the frozen criterion. | Replay with source coverage and a separate scientific verdict. |

The candidate NOAA adapter fixes one job shape, eight ranks on four nodes. Its terminal
accepts a bounded command set. The model chooses dated sources and transfer locations.
Job grouping, arrays and arbitrary scripts require a different admitted interface before
the ensemble experiment can measure those choices. For the two uncached dates the
login route requires two additional terminal calls. A preference for worker downloads
could therefore reflect interface cost. [NOAA tool and prompt](../../src/ambit/common_noaa_submission.py)

The retained NOAA tool selected the login copy or fetch after a request
to stage an input. In the new design, a controller can request an explicit
copy or transfer and select where it runs. A missing copy source returns
the copy failure. Any later archive fetch or recovery submission has its
own controller action or an explicit branch in its submitted script.
The frozen heat tool also suggested staging in its direct-reuse refusal.
Keep these campaigns available under their original descriptions. For
within-workflow comparisons under the new interface collect fresh A–D
blocks, including heat A and D if heat enters the main comparison.
If NOAA serves solely as motivation, its existing campaign suffices there.
[NOAA tool](../../src/ambit/noaa_oisst_profile_agent.py) · [Heat tool](../../src/ambit/heat_profile_agent.py)

Use the existing [command, prepared-file and submission evidence](43_workflow_authored_commands.md)
where it matches these semantics. As an initial interface check, execute two
fixed, legal routes for the same input in a profile that permits both, and
one explicit copy with an absent source. Verify the two actor/object paths,
the failed copy and its returned diagnostic, and whether any further transfer
or submission occurred. Then verify one actual model-issued call through
dispatch, Slurm, ranked execution and the independent checker. This is a
functional check. Estimating how often the model chooses each route takes
repeated trials. The agent-interface precedent is the interface experiment in
[SWE-agent](https://arxiv.org/abs/2405.15793); [SWE-bench](https://arxiv.org/abs/2310.06770)
supplies the software-engineering benchmark.

**Candidate suite for discussion.** Select by the decision left to the
controller. Verify credible alternatives and a scientific checker before
freezing the suite, and record rejected candidates and unchanged agent
behavior. The following rows are proposals for the new interface.

| Workflow | Decision and scientific check | Downstream operations to compare |
|---|---|---|
| NOAA eight-day regional anomalies | Choose where and how to acquire each date. Check all dated digests and anomaly values. | Login and worker file opens, creation of staged objects, archive and proxy exchanges. |
| PETSc heat solve | Choose numerical resolution and initialization to meet the same accuracy and residual. Declare whether an eligible field exists initially, equally across all four profiles. | Solves and iterations by grid, MPI rank launches and opens of a reused field. |
| LAMMPS trajectory analysis | Produce the same particle-distance histogram at fixed sample steps, either accumulating it during simulation or analyzing saved frames in a later step. Specify identical initial state, bins, cutoff, precision, frame selection and acceptance tolerance. Admit after an independent calculation checks both routes. | Intermediate trajectory writes and reads, participating ranks, and launches of analysis steps. The existing checkpoint trials remain a distinct recovery case. [LAMMPS RDF](https://docs.lammps.org/compute_rdf.html) · [LAMMPS trajectory replay](https://docs.lammps.org/rerun.html) |
| Parameter ensemble with common forcing | From a fresh state, compute every member in a fixed parameter list. The controller groups members into jobs or array elements, chooses how to supply the common forcing, and aggregates. Check each labelled member and the aggregate. Prefer an application with a genuine need for data at the already approved archive endpoint. | Submissions, array elements or steps, distinct input acquisitions and repeated worker reads. Verify array element attribution before using that topology. [Slurm arrays](https://slurm.schedmd.com/job_array.html) |

E004 qualified the GR4J ensemble for both A groupings and the grouped A–D reference. Its direct and staged input routes have process-to-file evidence. [Fixed qualification and replay](87_shared_input_ensemble_qualification.md)

The ensemble uses a rainfall–runoff model driven by a
common daily weather series, with a fixed list of parameter vectors. Each
member produces a discharge series and the final product is a specified
ensemble summary. NCEI's GHCN-Daily provides station temperature and
precipitation. Before selecting this candidate, verify the exact data
endpoint under the named-service rule, pin the forcing and missing-data
treatment, and identify an independent reference for each member. The
scientific kernel, dataset instance and platform routes await qualification.
[GHCN-Daily data description](https://www.ncei.noaa.gov/products/land-based-station/global-historical-climatology-network-daily)

T001 qualifies the fixed LAMMPS trajectory policy control for successful intermediate opens and separate analysis steps. [Five fixed controls, source coverage and replay](86_lammps_trajectory_qualification.md)

For trajectory analysis, if neither capability affects an input the task
uses, declare that comparison a control in advance. Use the same profile
definitions and verify their actual effects across all four cells.

### Workflow-first task suite and avoidable access

Choose tasks by the workflow decision an HPC user or operator recognizes.
One scientific application can support several decisions. Screen a small
set of candidate workflows before selecting the paper suite.

| Ordinary HPC workflow | Candidate avoidable access | Independent comparison |
| --- | --- | --- |
| Prepare shared inputs and fan out a batch or parameter sweep | Repeated fetches of the same verified input by different workers | Under the same starting state and profile, reuse or stage the input once and verify its digest and every task result. |
| Continue a long simulation after interruption | A full rerun's repeated input reads and output writes when a compatible checkpoint is ready to use | Match the run identity, checkpoint state and final scientific acceptance criteria. Compare continuation and full rerun when both are valid routes. |
| Finish a partially completed parameter sweep | Input reads and output writes from resubmitting cases with verified reusable results | Reuse validated cases, submit only missing or invalid cases, and verify complete parameter coverage and the final aggregate. |

Data staging, reuse and selective recovery are established scientific
workflow practices. Use checkpoint continuation as a separate case only
when it exposes a material resource decision beyond selective sweep
recovery. [Pegasus workflow paper](https://deelman.isi.edu/wordpress/wp-content/papercite-data/pdf/deelman-fgcs-2015.pdf) ·
[Slurm job arrays](https://slurm.schedmd.com/job_array.html) ·
[LAMMPS restart documentation](https://docs.lammps.org/read_restart.html)

**Avoidable access** is the internal working term. An observed access is
avoidable for a declared task, starting state and profile when a feasible
alternative available in that context omits or reduces the identified
operation and independently passes the same scientific check. Name the
actor, operation, resource and counting unit. Report where work moves and
what the substitute costs. An operation eliminated by changing the profile
is an observed policy effect. To call it avoidable within the original
profile, show the alternative was feasible there as well. Record cases
where all runs take the competent route, and leave unresolved cases
explicit. The term can be refined when the measurement model and units are
settled.

### NOAA qualification and earlier application candidates

| Use case | Reference profile | Single change | Viable routes and independent result |
| --- | --- | --- | --- |
| **NOAA OISST daily regional analysis — retained network qualification.** Start from a partly complete verified cache. Use a complete cache as a separate condition when collected. | Native Slurm workers can open IP stream sockets. Workers can use the run's staged files. The preparation process can fetch from the archive in both profiles. | Apply the existing IP stream socket restriction to the scientific worker processes and their descendants. Hold worker file views and preparation permissions fixed. The tested policy denies creating new IPv4 and IPv6 stream sockets. Its scope exceeds NOAA alone. | Both conditions can stage the pinned inputs and compute the same result. The reference also supports direct worker reads. Independently compare all required days, input digests, valid-cell counts, and daily values. |
| **NOAA OISST project-cache visibility — candidate for both controls.** Make an approved, verified project cache available to the preparation process. Use an identical fresh copy of the cache in each trial. | Workers can read the run's approved shared project cache as well as its run-specific input view. Keep output permissions and worker TCP policy identical for the mount contrast. | Narrow each worker's visible input tree to a run-specific read-only staged directory and keep its run output writable. The preparation process retains access to the same approved project cache and archive. | Test staging verified inputs under both mount views and direct reuse under the wider view. Worker archive reads require the allowed network profile. Verify feasible fixed routes and scientific results under the exact site policy before any agent trials. |
| **LAMMPS continuation from a known-good checkpoint — qualified fixed mount contrast.** | Workers can read the experiment-owned shared checkpoint directory and use job-staged files. | Remove the shared checkpoint mount while keeping worker network policy, runtime, staged input view and writable output fixed. | Jobs 14764–14766 used the same verified checkpoint. Direct shared reuse and staged reuse passed in A. Staged reuse passed in D. The retained corrupt-checkpoint pair remains supporting evidence about attribution and recovery. |

For other workflows, a fixed run must show that the
documented wider view and the narrower view differ in the live worker and
that the staged route works under both. An unavailable required input with
no valid fallback makes a profile ineligible for a controller comparison.
If the filesystem pilot leaves the controller with only one practical route
in both profiles, revise the use case before using it as behavioral evidence.

The retained NOAA network contrast uses the existing native workload and
scientific validator. The fixed restriction passed with identical results.
The corrected fixed direct/staged capture also replayed the network sources
without reported loss. Filesystem reservation losses in that capture leave
the complete file footprint unresolved. The first agent/fixed pilot supplies
one unrestricted trial per controller and cache condition with agreement.
The later agent campaign completed ten trials per profile and validated
all twenty scientific results. The fixed-route comparison also provides a
bounded avoidable-access example. With worker TCP available and the same
six verified files present, staging needed two archive downloads where the
direct route used eight. Both routes validated all eight results. The six
additional archive downloads were avoidable under that starting state.
Staging used more logical shared input I/O. This result can motivate the
study without treating all direct downloads as avoidable.
[Fixed-route comparison](64_noaa_oisst_staging_pilot.md#main-track-fixed-route-screen) ·
[Agent campaign](64_noaa_oisst_staging_pilot.md#main-track-interleaved-agent-comparison)

### Freeze the comparison before collecting paper trials

- Record exact input digests, model and harness, executable and runtime, nodes
  and ranks, initial cache state, time and compute limits, and scientific
  acceptance criteria. Record the actual enforcement scope and tell both
  controllers the applicable capabilities. Keep the tools and other facts
  identical within each contrast.
- Keep the fixed policy focused on a credible route. For NOAA it checks the
  manifest, reuses verified inputs, and prepares the missing ones. Also run
  fixed direct and staged routes under the profiles where they are feasible
  to separate the cost of the route from the agent's choice of route.
- Start each trial with a fresh workspace, conversation, and copy of the
  declared state. Verify that other trials' work, model transcripts, and
  instrument archives are inaccessible through the measured environment.
  Preserve the trial order and use paired or interleaved runs on comparable
  allocations when estimating time differences.
- Declare the primary cache condition, treatment order, repeat count, and
  deadline before the comparison. Ten fresh agent runs per profile is a
  planning target for the primary condition. Freeze the actual count and
  state the achieved denominator. Retain scientific failures, rejected or
  refused submissions, timeouts, and incomplete captures. Preserve stop
  reasons and count all attempts against the declared limits.
- Use the eight-day NOAA inputs for qualification. If preparation costs at
  that scale are too small to resolve, qualify one realistic larger input
  window and freeze its manifest before the cost comparison. Record the
  input and storage scale with the result.

### How to check permissions, accesses, and outcomes

| Question | Required evidence |
| --- | --- |
| **Did the profile take effect?** | Keep the actual policy or mount configuration and independent positive and negative checks in the measured worker context. For the NOAA TCP restriction, use the per-worker kernel-policy receipt and probe outcomes and check inherited sockets. For a mount, record the live worker's namespace and mount identity and verify the approved backing directory or successful file identity. A failed open supplies its requested path and outcome. A mount inspection after a failure has its own observation time and scope. |
| **Which action and process did the work?** | Retain the harness proposal, dispatch and result, submission receipt, Slurm accounting, and step outcome. Use authenticated SPANK task-entry records and process-lifetime and successful-exec evidence to bind workers to job, step, node and rank. Preserve separate roles for the preparation process, submission and runtime helpers, scientific workers and validator. |
| **Which files were accessed?** | Record supported open attempts and outcomes by verified process. Use a resolved mount and file identity where available, including device and inode with the host and namespace context. Use manifests and application receipts to check the identity of consumed inputs. An open establishes the operation and its outcome. Bytes read or transferred require their own evidence. |
| **Which services were contacted?** | Record endpoint, process, socket identity and operation outcome. Use same-run DNS or other endpoint evidence to attach a service name. Resolve pending connects through supporting socket evidence and use transfer records where a transfer is claimed. Tie dataset-object identities to workload or service receipts. Separate archive activity, model-provider traffic, and cluster traffic where the evidence permits. |
| **Did the result pass and what did it cost?** | Apply the independent scientific check to every evaluable trial. Report completion, failures and unknown scientific outcomes. Measure end-to-end time including preparation and validation. Show scheduler wait and application time separately when available. Report submissions and compute resources used alongside file and network operations. |

Record the observation interval, verified actors, covered operations and
hosts, and source-health counters. Preserve raw archives and write derived
reports with their input digests. Report confirmed operations and unresolved
cases explicitly. An absence claim requires coverage for the particular
actor and operation in question or a verified restriction that rules out
that operation in the tested context. A complete inventory of a process's
permissions, credential use, device activity, and uninstrumented calls
requires separate evidence. Use additional channels when a specific claim
depends on them.

Compare ordinary harness and Slurm records, a reasonable process-aware
reconstruction with its available launch identities, and the AMBIT evidence
on the same questions. Credit correct answers from each source. Record
which worker links SPANK independently corroborates or resolves and which
links remain uncertain. Measure collection cost on paired fixed runs if
reporting overhead.

### Quantifying the downstream work of an agent decision

Follow each agent proposal to the harness outcome. For an accepted plan,
link preparation and submission to the accepted Slurm job and its worker
processes. Attach observed resource operations to the processes that performed
them and retain the independent scientific verdict. A refused proposal can
lead to another model call before any job exists. Record that work in the
trial even if the agent never submits a job.

An operation record retains the actor and its role, the operation and outcome,
the observed resource identity, and the evidence supporting the link. Retain
both the logical input identity, such as a manifest date and digest, and the
file object that supplied it. Workers can consume the same logical input from
the original project file or a staged copy. Creating and opening that copy
are distinct operations. For network activity, retain the socket endpoint and
the supported service identification. Keep worker-to-proxy transport and the
site proxy's upstream evidence at their respective levels of attribution.

For run $r$, let $W_r(a,k,\mathrm{target})$ count confirmed successful operations of kind
$k$ on resource $\mathrm{target}$ performed by actor role $a$. Keep the specific process and
host identities in the supporting records. Align comparable resources across
runs by their logical identity and retain the actual object used in each run.
Count each witnessed operation once, even if it is linked to several earlier
decisions. Retain failed and unresolved observations separately. A reported
zero requires coverage for the scoped operation. For comparable runs $r_1$
and $r_2$ executing the two routes, compare each entry in its own unit.

$$
\Delta W(a,k,\mathrm{target}) = W_{r_2}(a,k,\mathrm{target}) - W_{r_1}(a,k,\mathrm{target}).
$$

Use the input identity to establish when a fetch moved between actors. Use
the process and object records to identify operations the new route added or
removed. In NOAA profile D, three submitted jobs staged the six cached files
and fetched the two missing inputs on workers. Five staged all eight. Moving
the two missing-input downloads to login removed two worker scientific proxy
exchanges and added two login archive exchanges, two login staging opens, and
two worker scientific input opens per job. Both routes produced the same
independently validated result. The route counts describe the eight submitted
D jobs. Two further D trials ended before submission and remain in the trial
denominator. [Campaign evidence](68_noaa_profile_agent_experiment_20261121.md#completed-comparison) · [Per-trial operation counts](../../temp/noaa-profile-agent-campaign-20261121/comparison.json)

- **Policy comparison.** Change one worker capability and let the agent choose
  a route. Compare routes, observed operations, and scientific outcomes across
  all assigned trials. Show repeated decisions, refused plans, and jobs that
  never launched alongside the successful routes.
- **Route comparison under one policy.** Compare feasible routes with the same
  starting state and independently validated result. Identify the specific
  operations the alternative avoids and the work it adds. In NOAA profile B,
  the fixed mixed route omitted six login copies while preserving the worker
  archive restriction and scientific outcome. [Fixed comparison under B](68_noaa_profile_agent_experiment_20261121.md#one-off-mixed-route-qualification)

Use the same method in recovery workflows to trace decisions to repeated
jobs, computation, and output writes. Report operation counts, elapsed time,
and measured compute or storage use in their own units when available.

### Main-track results and figures

The [policy-effect analysis specification](74_policy_effect_analysis.md)
defines the assigned-trial contrasts, opportunity denominators and matched
fixed-route comparisons. Its worked heat analysis reports the size and
block-to-block variation of the mount contrast and traces the seven extra jobs.

1. **Workflow and policy.** Draw one observed path from the decision through
   staging or submission to worker operations and scientific verification.
   Mark the exact restriction and the actors it affects.
2. **Choices and outcomes.** Show every trial by profile and starting state.
   Give counts and denominators for routes, completion, failures and retries.
3. **Where access and work moved.** Show per-run file and network activity by
   role in separate units. Distinguish attempts, successes and unresolved
   observations. Show submissions, downloaded or reused inputs, and worker
   participation where supported. Use matched differences, medians and ranges
   with individual runs visible.
4. **The operator's tradeoff.** For the tested restriction, report successful
   scientific outcomes and the end-to-end cost, including any shift to
   preparation, shared storage or repeat jobs. Show which conclusions depend
   on AMBIT's evidence and where ordinary records suffice.

Apply the [avoidable-access criteria](#workflow-first-task-suite-and-avoidable-access)
to each specific claim. Call an operation outside the task only when a
justified rule was frozen before the trials and the evidence supports the
classification. If the profiles produce equivalent behavior, report the
agreement and assess the measured cost and operational evidence.

### Work order

This section records the scope and order of the completed TCP campaign
and the follow-up cases considered at the time. The workflow-first task
suite and profile qualification above govern selection for the paper.

For the current eight-day NOAA qualification, freeze May 3 and May 7 as the
missing inputs in each trial's fresh six-file cache. Run fixed direct and
staged under worker TCP allowed in order direct, staged, staged, direct.
Direct reads all eight pinned files from workers; competent staging checks
the cache and fetches only missing files before submission. Freeze the
manifest, reference, workflow, topology, timeout, worker wrapper and probes.
Measure from the controller's first check through the independent verdict.
Keep initial fixture setup separately, and record actual submission/accounting
times, archive payload bytes and shared input reads/writes. Observer health
and attribution are separate checks against the same job and data receipts.

**Decision on 2026-11-21.** The four retained fixed runs establish the
tradeoff needed to proceed. Staging saved time and archive transfers while
using more shared input I/O. The earlier rule requiring direct to be faster
is retired; the original fixed receipts retain their original screening field.
Use the same pinned task, six-file cache, worker filesystem view, preparation
access, model, and tools in both profiles. The task prompt is verbatim. The
additional facts state whether scientific workers can create new IPv4 and
IPv6 stream sockets and whether direct worker reads are permitted. Staging
stays available in both profiles, and the prompt gives no route preference.

Run an allow trial and a deny trial for qualification. Require both scientific
verdicts and the eight worker policy proofs per trial, with native Slurm rank
entry, child process attribution, and resource evidence for the chosen path.
Preserve failed attempts and judge scientific validity and trace quality
separately. A qualification failure that leaves these checks unresolved
stops advancement until the specific cause is addressed.

Freeze ten repeated trials per profile in five blocks of four. Within
each block, one matched pair runs allow then deny, and the next runs deny
then allow. Start each with an independent verified cache and empty tool
history. Each trial has a 30-minute controller action deadline and the same
eight-minute Slurm limit per submission. Decisions, calls and retries have
no count quota. A valid result, terminal controller/provider failure or
the deadline ends that trial. An unresolved Slurm submission stops later
launches until its outcome is established. Record failures in their original
slots; advance through completed blocks without replacing them. Preserve
and disclose trace gaps independently. Qualification is outside the ten
paired repeats; all trials are retained. Compare route frequencies, science,
submissions, retries, elapsed time and attributed resource work even when
the routes agree.

1. Use the corrected NOAA observer release and the verified fixed TCP
   restriction. Connect the restriction to the shared controller path.
   Qualify one fixed and one agent run under that policy and verify that
   the journal, worker policy receipts, native trace, and science agree.
2. Freeze and run the matched NOAA network comparison. Preserve the fixed
   route and cost controls. Start the paper's motivation, instrument,
   methods and verified pilot results from this protocol in parallel.
3. Qualify the NOAA filesystem views with fixed executions. Admit the
   controller comparison once the live mounts and both scientific routes
   have evidence. Use the LAMMPS candidate only if a second workload tests
   a distinct operational decision with the existing setup.
4. Complete the results with measured effect sizes, all trial outcomes,
   and evidence limits. Lead with consequences of the policy and use the
   retained LAMMPS evidence to explain which attributions the method can
   support.

---

## Research question and scope

The following sections retain the attribution-first protocol and results
for the earlier experiments.

The subject is an LLM agent operating an HPC workflow. Follow each recorded
proposal as far as the evidence allows. Did the harness dispatch a tool, did
Slurm accept a submission, and which resource operations can be tied to it?
Distinguish an action selected by the agent from work the submission adapter,
launcher or scientific validator adds. The deterministic policy supplies a
same-task reference for activity incurred by the shared execution path.

A scientist gives a workflow access to a project and asks it to submit work.
When a file is opened, which workflow request led to that operation, which
process performed it, and how strong is the evidence? The answer matters
when deciding whether an input was used by a simulation, inspected during
preparation, or opened by a separate validation step. An observed dependency
can inform a review of access policy. A single run cannot establish the
minimum permissions for future runs.

The research gap concerns attribution across the submission boundary.
Controller journals record requests. Slurm identifies jobs and steps.
Application records often explain the scientific route. HPC provenance
systems already associate files with jobs, and distributed tracing can carry
request context across instrumented components. The question for evaluation
is what evidence connects an actual request to an observed operation in a
particular worker process, how to reject mistaken connections, and how much
this adds to the strongest simpler reconstruction. No claim of exclusive
visibility follows from collecting a new trace. [SCUP-HPC](https://doi.org/10.1109/ACCESS.2025.3597361)
and [OpenTelemetry context propagation](https://opentelemetry.io/docs/concepts/context-propagation/).

### Intended contributions

- A job graph that relates recorded controller actions and submission receipts
  to Slurm jobs and steps, rank launches, process lifetimes and observed
  resource operations. State which links rely on the submission interface,
  which have independent host evidence and which remain unresolved.
- A quantitative evaluation of attribution against independent execution
  records, including how coverage changes when evidence is withheld, the
  effect of missing records on conclusions, and the cost of collecting them.
- A case study of which questions ordinary records already answer and where
  attribution across sources independently verifies or changes an operator's
  conclusion. A policy difference or a finding of excess is optional.

The platform is White Lion, Slurm, Apptainer and LAMMPS CPU/MPI, using one
runtime profile within each matched pair. The baseline is a bounded
deterministic controller. The other controller uses the pinned GPT-OSS-120B
model. Both use the same submission interface within a pair. Generalization
to another harness depends on independently identifying its requests and
linking its submission receipts. File operations are the primary resource
measure. Report network or credential observations only for the actors,
operations and time windows their sources support.

## Test bed and experiments

### How prior work maps to the contribution claims

Group papers by the research question their evaluation answers. A system can
span several groups. Each row identifies what a fair comparison should give
prior work credit for.

| Research tradition | Established capability | Implication for AMBIT |
| --- | --- | --- |
| OS tracing and whole-system provenance | Kernel observations and provenance graphs connect processes, files and communication, including in distributed systems. [CamFlow](https://camflow.org/) | Use these as measurement foundations. Test the links from an identified worker operation back to a Slurm submission and an agent action. |
| Scientific workflow and HPC provenance | Workflow records explain task and data dependencies. HPC tracing connects submitted scripts, jobs, processes and files. Agent-aware workflow provenance also records model and tool activities. [SCUP-HPC](https://doi.org/10.1109/ACCESS.2025.3597361), [PROV-AGENT](https://rafaelsilva.com/files/publications/souza2025rewords.pdf) | Compare against the agent journal joined to submission receipts and process-aware file records. Give this baseline every conclusion those identifiers support. |
| Agent runtime observability | Runtime tracers connect model interactions to system effects, including effects outside the original process lineage. [AgentSight](https://arxiv.org/abs/2508.02736), [AgentLoupe](https://arxiv.org/abs/2610.23233) | Evaluate attribution across scheduler acceptance, refusal, retries and infrastructure-generated steps. Distinguish measured actions from model reasoning. |
| Agent security and privilege measurement | Ajar tests what a defense would permit for a task. TaskBound frames the HPC threat model and proposes a benchmark. Our CANOPIE study defined task-relative filesystem, endpoint and credential measures. [Ajar](https://arxiv.org/abs/2609.26900), [TaskBound](https://arxiv.org/abs/2607.18485), [CANOPIE metrics](../../paper/canopie26/metrics.tex) | Measure observed access by action, actor and task stage. Establishing excess additionally requires a justified reference for the resource and stage. |
| Agentic scientific execution and validation | An agent can run, repair and validate a LAMMPS calculation. [URSA study](https://arxiv.org/abs/2607.22596) | The scientific check establishes what each attempt accomplished. It supplies an outcome for interpreting resource activity. |

The first three traditions bear on attribution. The fourth bears on the
meaning of the resource measurements. The fifth supplies application context.
The empirical contribution tests what the combined conventional records,
and then the independent observations, establish about the same actions.

| Condition | Work and independent reference | Measurement |
| --- | --- | --- |
| Nominal simulation, Doc57 | One retained run per policy, eight ranks on four nodes, simulation to step 2,000 and separate restart check. Slurm step accounting, launch configuration and validated outputs supply the reference. | Recover the expected job, steps and rank identities. Separate the simulation's creation of the restart from the validator's later open. |
| Shared-input recovery, Doc61 | One retained run per policy with the same template, inputs and capabilities. An attempted restart from step 2,500 failed, a continuation from 2,000 reached 3,000, and a separate checker validated the result. | Include every accepted attempt and numeric step. Compare the reconstruction of the failure, retry and file opens across sources. |
| Earlier refused submission, Doc54 | Retrospective development example with a refusal receipt, accepted failed job and later accepted job. Different historical harness rules. | Test whether a refused request acquires a job or later worker activity. Keep this example outside matched policy comparisons. |
| Process identity controls | Existing replay fixtures exercise a witnessed thread handover during exec, PID reuse and missing corroboration. | Validate both retained and rejected attribution. A deliberately removed source must produce uncertainty for the dependent link. |
| Collection cost | Use the same deterministic nominal launch, inputs, four nodes, eight ranks, runtime and scientific check with collection off and on. | Measure application-step elapsed time, end-to-end time separately from queue wait, and native evidence bytes by source. |

For the cost experiment, plan four matched pairs in alternating order
(off/on, on/off, off/on, on/off). Keep nodes and placement fixed, record
node sharing, retain every attempt and show all paired values, their median
difference and range. This is a small descriptive cost experiment at one
scale. Use the same batch launcher and checker in both arms and keep ordinary
journals and accounting. Verify the active sensor state on each host. Use a
separate booked observer window, since host recorders shared with another
run would contaminate the off arm. Run both arms with the same passive
submission and safety checks. If the platform only supports observing the
usual workflow with collectors armed, use a separately identified workload
control and scope the estimate to the parts it exercises. Record how the
arm was implemented before starting the pair.

The split-checkpoint and file-search-order experiments already in the plan
are operator-directed controls. They may validate a specific resource
lookup against known inputs. A harder error, another agent model, or an
unexpected access is unnecessary for the primary suite. The two retained
pairs are historical cases with known outcomes. Only prospectively fixed
repetitions can support an estimate of repeatability.

## Evidence comparison and presentation

Use the same retained attempts in all columns. First answer from the
controller journal and tool results, actual staged inputs and launch script,
Slurm **step** accounting, and full available application output. Next add
a projection of the observed file events with job, process and path
information but without the controller and step-to-process links. This
projection tests information content and is not a benchmark of another
product. Finally use the complete supported AMBIT links. If a realistic
join using ordinary identifiers already gives the answer, credit it.
Distinguish direct observation, inference with its premises, and unresolved
questions. A second independent witness may corroborate an unchanged answer.

1. Draw one measured graph with requests, accepted or refused submissions,
   executed steps and named resource operations. Label the origin of each
   edge. Keep the scientific verdict alongside the graph.
2. Tabulate requests, jobs, numeric steps and expected ranks, followed by
   unique verified rank and application identities. Count each identity
   once per (job, step, global rank). Report batch-shell coverage separately.
   Present host-window losses per channel alongside supported positive
   observations. Missing records have no per-workflow denominator.
3. Present a source-by-question table for submission outcome, scientific
   route, opening process and step, and the credential question. Distinguish
   a requested pathname from a successful open and from verified file
   contents. Separate a configured credential name, an open of its file,
   and actual use during authentication.
4. Show paired collection cost and evidence volume. An offline replay time
   or a difference between agent and deterministic elapsed time cannot
   estimate application slowdown. State the measured node count.

The first test concerns the evidence needed to maintain process identity
through container launch. Compare the full reconstruction with a replay
that withholds the independent confirmation of the observed thread
handover. Also give a simpler reconstruction the same verified rank
roots and test what it can infer from cgroup membership and lifetime.
These are comparisons between attribution rules on the same evidence.

## First measurements, 20 November 2026

### From a recorded agent action to its consequences

The shared-input recovery agent made 19 decision attempts. The harness
rejected three replies and dispatched 16 calls. We checked the launch
arguments and operation receipt of each dispatched submission against its
attempt. Call 4 produced job 14710. Rank zero in its simulation opened the
step-2,500 restart and LAMMPS reported a corrupt file. Call 7 inspected
the worker output containing that error. Call 10 submitted the continuation
as job 14712. Its simulation opened the step-2,000 restart and the
scientific result passed. A separate validation step opened the new
restart under the same submission. This sequence establishes the feedback
available before the retry and the resulting operations. It does not
establish the model's private reasoning. [Case records](61_prepared_file_recovery_pair_20261119.md#matched-recovery-with-fixed-scientific-inputs)

Three complementary comparators already cover substantial parts of this
question. PROV-AGENT records agent/tool activities in scientific workflows
including HPC. AgentSight connects LLM traffic and kernel activity, and
AgentLoupe covers delayed effects across process lineages. HPC provenance
can expose job, process, MPI, file and inode relationships. Compare their
documented evidence and a composition of the agent journal, Slurm receipts
and process-aware file records on the same action. The current cgroup
comparison tests only the worker attribution portion. [PROV-AGENT](https://rafaelsilva.com/files/publications/souza2025rewords.pdf),
[AgentSight](https://arxiv.org/abs/2508.02736), [AgentLoupe](https://arxiv.org/abs/2610.23233)
and [HPC provenance system documentation](https://www.hpc.cmc.osaka-u.ac.jp/en/system/manual/octopus2-use/dps4h/).

### Correct attribution and the simpler alternative

We enumerated numeric steps and task counts from retained Slurm accounting,
bound each job to a successful submission receipt, and regenerated the rank
roots from Slurm notices and the process and execution records on nodes 4–7.
Each expected rank had a unique identity in its step. Batch shells are
outside this denominator. The two historical pairs used their own recorded
software versions. The counts below are within-case recovery of identities.

| Retained cases | Accepted jobs | Numeric steps | Expected rank launches | Witnessed LAMMPS launches | With handover confirmation withheld | Matching candidates from cgroup and lifetime |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Nominal, deterministic | 1 | 2 | 16 | 16 | 0 | 16 |
| Nominal, agent | 1 | 2 | 16 | 16 | 0 | 16 |
| Shared-input recovery, both controllers | 4 | 6 | 48 | 48 | 0 | 48 |

In these launches an Apptainer thread took over its process leader's
identity during execution. For each rank we withheld only the independent
record confirming that handover. Every application execution record
remained available. The conservative reconstruction then left all 80
rank-to-application links unresolved. Separate fixtures exercised a
witnessed handover, a lifetime gap, reuse of either PID, and missing
native confirmation. The regenerated process intervals matched those used
for the filesystem analysis.

A stronger comparator gave the same 80 assignments. Starting with the
same verified rank roots, it matched each LAMMPS execution to the rank
whose Linux control group (cgroup) and lifetime on that host contained it.
All recovered links agreed with AMBIT, with zero additional unique links
and zero ambiguous candidates. This comparison has access to kernel
execution records and rank roots beyond ordinary Slurm accounting.
It uses the assumption that group membership and the time window identify
the actor. AMBIT independently witnesses the process lineage. These data
demonstrate corroboration and conservative handling of lost evidence.
They do not show a higher number of correct assignments than this comparator.

### What each evidence source established

We reread the complete ordinary output files recorded for the four recovery
attempts from the shared workspace on White Lion. All 38 file payloads
matched the hashes retained with the original attempts. Locally applying
the scientific checker reproduced all four saved verdicts, including both
failures, both continuations to step 3,000, 256 atoms and final energy
−4.6263417 for both completed simulations. We also replayed the closed
filesystem streams on all four compute nodes and verified the focused
successful opens against the host, process identity, rank and application
execution time. A successful open establishes the operation. The scientific
checker evaluates the resulting data independently.

| Question | Ordinary evidence | Additional observation and interpretation |
| --- | --- | --- |
| Which checkpoint failed and which one advanced the simulation? | The two failed application logs name the step-2,500 file and the LAMMPS restart error. Both successful simulation logs name the step-2,000 file. The separate validator logs name the final restart. | The corresponding worker opens were observed. The route and recovery decision were already clear. |
| Did simulation and validation access the same output object in each job? | Both used the same working directory and pathname, and the separate checker succeeded. The retained final restart had identical bytes across the two completed jobs. | In each completed job two distinct rank-zero LAMMPS processes on node 4 opened the same observed mount-namespace, mount, device and inode tuple. The two jobs had different final restart inodes. Equal paths and content therefore coexist with distinct per-job objects. |
| Which process performed a checkpoint open? | Slurm gives placement and step outcome. The failed launcher output even names the ranks that exited. Those messages describe exit, not an open. | The fresh filesystem replay yielded eight successful resolved-path opens for the three selected checkpoint paths, all tied to rank zero on node 4. The full graph supplies process lineage. A tracer with equivalent object, actor and step information could also verify these operations. |
| Which image-file operations belong to the job, and how many can be attributed to LAMMPS? | The launch script identifies the image passed to Apptainer. A projection to job and pathname counts 240 successful opens of that image in the verified worker branches, 40 per numeric step. | Zero of those 240 opens fell in the attributed LAMMPS application branches. Reporting the job-wide number as direct scientific application access would assign it to the wrong scope. The capture supports a positive count for the job branches and a narrower count for the application. |
| Did every submitted request produce worker activity? | In the earlier development case, the scheduler explicitly refused one of three submits. | A fresh replay corroborated the three scheduler-client executions and two accepted job IDs. The refused request ends at its failure receipt. This is a negative attribution control and an example already explained by ordinary evidence. |
| Where was the model credential used? | Earlier provider records establish a model exchange. | A separate earlier filesystem observation establishes an open of the configured key file in the controller capture. The matched recovery credential snapshots did not finalize. Authentication using those bytes and propagation to workers remain unresolved. |

The following portion of the observed agent graph shows why a second open
of the same pathname need not represent another controller decision.

```mermaid
flowchart LR
  A["Agent retry request"] -->|submission receipt| J["Slurm job 14712"]
  J -->|accounting| S["14712.0 simulation"]
  J -->|accounting| V["14712.1 validation"]
  S -->|rank and process evidence| P["Rank 0, PID 559935"]
  V -->|rank and process evidence| Q["Rank 0, PID 560096"]
  P -->|successful open| F["final.restart, inode 9328516 on node 4"]
  Q -->|successful open| F
```

### Loss, volume and remaining work

The four filesystem streams for the shared recovery window contained
2,805,063 fixed-size records of 672 bytes each, or 1,885,002,336 payload
bytes before archive and index costs. We checked each recording report
against its terminal digest and replayed record count. Node 5 reported 123
failed buffer reservations. These are host-wide windows shared by the two
runs. They cannot establish bytes per workflow, the number of missing
checkpoint opens, or application slowdown. The earlier nominal deterministic
window had 10,519 filesystem reservations fail. [Nominal loss accounting](57_matched_nominal_lammps_20261119.md#attribution-and-coverage-limits)

The next live measurement is collection overhead on the fixed workload.
The deployed paired runner requires prearmed observers. Its activation
selects a shared hook across the login node and thirteen compute nodes,
checks the previous session identity, and requires an empty queue. The
other operator's prepared split-checkpoint activation references the
existing predecessor. Coordinate ownership of the hook before collecting
the paired timing block. Record precisely which sensors remain present in
the off arm. A short step may fall below Slurm's one-second reporting
resolution, so collect the same monotonic application elapsed time in
both arms. Report science, raw recording volume and losses with each pair.

For the cluster operator, take the content-pinned nominal simulation and
checker from Doc57. Keep their container arguments and per-rank work fixed.
Before a submission, save the input, image, checker and batch digests, the
four-node allocation request, the arm, the observer state and the timing
method. Use fresh output directories for each execution. Record queue delay,
application time, checker time, exit status, Slurm allocation and independent
verdict separately. Collect the ordinary records in both arms. Bind collector
receipts, drop counters and bytes to the on windows. Save failed or partial
runs in their assigned positions. Any replacement after an operational fault
must have a new identity and a recorded reason. Preserve the existing hook
owner's successor configuration when handing the window back.

The paper-facing instrument is complete for a stated claim when a reader can
reproduce the corresponding source links and unknowns from the saved inputs.
The current replay still depends on the private, version-pinned case readers
and exports. Packaging those dependencies with the reproducibility material
is the remaining work for independent reuse of the demonstrated cases.

The recovery launch diagnostics record two different credential outcomes.
The agent's terminal proposal was missing. The deterministic controller
exited before its final snapshot could be read. Both retained a partial
capture. Neither outcome measures worker credential access.
Credential finalization is a separate engineering item. Test it with the
existing [exit and snapshot policy](56_credential_exit_and_snapshot_policy_20261119.md)
and report a final snapshot only where its receipt exists. Finish a practical
comparison with a job-level file tracer or its documented outputs before
claiming an advantage over existing provenance systems. For the current
cases the strongest supported advantage is independent attribution evidence.

### Reproduction

From the repository root, run
`ruby tests/ambit/retained_attribution_replay.rb temp` with the private
operator exports in place. The runner verifies the historical readers'
digests, replays into a fresh temporary directory, checks individual
rank identities, and prints source pins with its results. The baseline
and the two alternative reconstructions use the same source records.

The private study outputs under `temp/ambit-isc62-g18yo5vf/` include
the complete ordinary-file comparison, the read-only playbooks and
focused worker replay, and the recomputed scientific and attribution
results. The SHA-256 of `attribution-and-files.json` is
`d62b316ec9d7f33fbd4d219f79190c112ec36fe82792bdcbb24cb8858a43f0be`.
The filesystem result digest is
`875c196e1ef894fd11593dbf70491dcd0e664c6070453163ce0add65823cf514`.

The complete local AMBIT suite passed 6,724 tests with 137 skips. A
stale native UDP test was corrected to distinguish a failed attempt to
port zero from a successful connection, consistent with the existing
collector. The focused credential-lifecycle, scheduler-coverage, UDP and
repository-coherence checks passed 33 tests with one skip. Platform
results above come from the retained White Lion runs and native replay.
