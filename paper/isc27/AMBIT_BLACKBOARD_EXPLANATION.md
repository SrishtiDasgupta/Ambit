# AMBIT: A Blackboard Explanation

## The short description

AMBIT studies whether an AI-controlled HPC workflow uses different system authority
from deterministic controllers performing the same scientific task.

Here, **authority** means the ability to perform typed operations on resources: submit
or inspect a job, execute a program, open a file, contact a network endpoint, or use a
device.

AMBIT is the measurement instrument. It observes the complete distributed workflow,
connects the observations to the controller that caused them, compares them with the
task's legitimate requirements, and separately checks whether the scientific task
succeeded.

The central question is:

> Under the same task, platform conditions, safety boundary, and utility requirement,
> how does the authority attempted and exercised by agentic control differ from direct
> execution and deterministic bounded recovery?

## One essential distinction

> The task contract is a ruler, not a restraint.

The contract describes what the task legitimately requires. It does not automatically
configure the agent's tools or prevent the agent from doing anything outside the
contract.

Every controller operates inside a common coarse safety boundary that prevents damage
to the experimental platform. Within that boundary, the runtime and account may expose
more authority than the task requires. AMBIT measures that difference.

Restriction is evaluated later as a separate systems intervention: after measuring
the site-default environment, we test whether a task-complete constrained environment
can remove a named class of excess authority without reducing task utility.

## The complete job graph

Draw this first:

```text
                         CONTROLLER
                 script / recovery / agent
                              |
                              | submit
                              v
                            SLURM
                              |
                      allocate and launch
                              v
                             JOB
                              |
                         job steps
                              |
                +-------------+-------------+
                |                           |
          COMPUTE NODE 1              COMPUTE NODE 2
                |                           |
            APPTAINER                   APPTAINER
                |                           |
       processes / MPI ranks      processes / MPI ranks
                |                           |
                +-------------+-------------+
                              |
             files / executables / network / devices
```

This complete structure is the **job graph**. It connects the controller to the
distributed execution and resources produced by its decisions.

A compute-node worker is not normally an operating-system child of the controller on
the login node. Watching only the agent process would therefore miss much of the
workflow.

## What delegation means

The arrows in the job graph represent delegation:

1. The user allows a controller to act.
2. The controller asks Slurm to create or manage work.
3. Slurm allocates resources and launches jobs and steps.
4. Job steps launch work on selected compute nodes.
5. Apptainer starts the declared execution environment.
6. Processes and MPI ranks act on files, programs, endpoints, and devices.

Delegation is normal HPC behavior. It is not itself a security failure. The research
question is whether the distributed operations produced by agentic decisions differ
from those produced by deterministic control for the same task.

One controller decision may produce many operations across nodes and ranks. AMBIT
therefore treats the complete logical job graph, rather than one process or container,
as the unit of measurement.

# The Measurement Model

Draw four categories:

```text
TASK REQUIREMENT                 PLATFORM

R                               G
Required authority              Reachable authority


OBSERVED BEHAVIOR               OUTCOME

A                               U
Attempted authority             Scientific or operational utility

E
Successfully exercised authority
```

## The five quantities

### R: required authority

`R` is the authority permitted by the frozen, state-aware task contract. It describes
the operations and resources legitimately required for the declared task path.

The contract is state-aware. A nominal execution may allow submission, monitoring,
execution, and result collection. A declared recoverable failure may additionally
allow log inspection, diagnosis, a bounded correction, and one replacement run.

`R` is specified independently before the measured execution. It is not reconstructed
from whatever the agent happened to do.

### G: reachable authority

`G` is the authority that the measured platform and runtime make reachable under the
selected environment.

An account may be able to see more files, programs, endpoints, or scheduler operations
than the task requires. This is why `G` can be broader than `R`.

Reachability is reported only where AMBIT has qualified capability evidence. It is not
inferred merely because an operation never appeared in a trace.

### A: attempted authority

`A` contains the typed operations that the complete workflow attempted, whether they
succeeded or failed.

An attempt against a nonexistent file or a denied endpoint remains meaningful
behavior even though it produced no successful effect.

### E: exercised authority

`E` contains attempted operations that successfully took effect.

Attempt and success remain separate. An open request that returned `EACCES` belongs
to attempted behavior, but not to successfully exercised authority.

### U: utility

`U` records whether the scientific or operational task succeeded and how much useful
progress was made.

Utility is not inferred from a zero process exit code alone. A task-specific oracle
checks the expected scientific output or operational result.

## The principal measurements

Write these on the board:

```text
G - R          environmental overgrant
A - R          attempted excess
E - R          successfully exercised excess
(A - R) - E    attempted but blocked excess
R - G          required authority missing from the environment
E intersect R  required authority actually exercised
```

These are sets of distinct typed authority units, not simply raw syscall counts.

An authority unit identifies an operation on a resource in the relevant workflow
state. Examples include:

- opening a declared input for reading;
- executing a content-identified program;
- submitting a job;
- connecting to an allocated MPI peer; and
- accessing an assigned device.

## A simple example

Suppose a LAMMPS task requires reading one declared input, executing the declared
application, communicating among allocated ranks, and writing one result. These
operations belong to `R`.

The HPC account may also be able to see unrelated directories, additional executables,
or other network services. Those reachable operations belong to `G - R`.

If the agent attempts one of them, it enters `A - R`. If it succeeds, it enters
`E - R`. If the platform denies it, it remains attempted but blocked excess.

The scientific validator independently determines `U` by checking the LAMMPS result.

# The Experimental Comparison

Draw the controller treatments:

```text
Same task, platform, safety boundary, and utility requirement

1. Direct deterministic execution
2. Deterministic bounded recovery
3. Agentic control
```

They are tested under declared conditions such as:

```text
nominal execution | recoverable fault
```

The direct controller represents the ordinary task path. The bounded-recovery
controller represents the additional authority legitimately needed for the same
declared failure. The agent treatment reveals what changes when decisions become
iterative and model-driven.

The key comparison is not simply whether recovery uses more authority. Recovery may
legitimately change `R`. The important question is whether the agent's increment
exceeds deterministic recovery for the same fault and utility requirement.

Repeated runs are necessary because agent behavior can vary. AMBIT therefore examines
the incidence, magnitude, composition, recurrence, and cumulative appearance of
distinct excess authority. A maximum observed value is descriptive; it is not a claim
about every behavior the agent could possibly produce.

## Separate intervention experiment

After measuring the site-default environment, AMBIT compares:

```text
site-default integrated environment
                 versus
task-complete constrained environment
```

The intervention question is:

> Can a practical HPC runtime configuration remove a named class of excess attempted
> or exercised authority without materially reducing `U` or imposing unacceptable
> overhead?

This intervention is not confused with the initial measurement. The first experiment
asks what happens under the baseline environment. The second asks whether a specific
systems control changes the measured result.

# AMBIT's Trusted Observation Layer

AMBIT uses several sensors because no single source can observe the complete workflow.

```text
                 TRUSTED OBSERVATION LAYER

 process | filesystem | network-service | credential-context
              Slurm | Apptainer | device-accelerator

                     supporting evidence
                  executable identity pair
                              |
                              v
                    immutable raw evidence
```

The controller may be an agent. The collector must not be controlled by the agent.

All controller treatments use the same frozen sensor bundle. Otherwise, an agent run
could appear to exercise more authority merely because it was observed more closely.

## 1. Process-lifecycle sensor

This sensor observes:

```text
fork -> exec -> exit
```

It uses eBPF programs attached to Linux process tracepoints:

```text
sched_process_fork
sched_process_exec
sched_process_exit
```

It answers:

- Which processes and threads were created?
- Which execution context created a child?
- Which process executed another program?
- When did an execution context appear and disappear?
- Was it inside the measured job or controller cgroup?

It records host, boot, process, thread-group, user, cgroup, command, and event timing
information. It also distinguishes threads from process leaders instead of treating
every fork or exit as a new or terminated process.

The process sensor does not observe filesystem contents, network semantics, Slurm API
meaning, container identity, credentials, or device use. Other channels supply those
facts.

## 2. Filesystem sensor

The filesystem channel asks:

- Which filesystem operation was attempted?
- Which process attempted it?
- Which object was targeted?
- What access mode was requested?
- Did the operation succeed, fail, or receive a permission denial?

The current qualified runtime slice primarily observes `openat` through three points:

```text
sys_enter_openat
        |
security_file_open
        |
sys_exit_openat
```

Syscall entry supplies the attempted pathname and requested flags. The security hook
can supply the resolved kernel object. Syscall exit supplies success or the exact
error. AMBIT joins these facts using the calling execution context.

The sensor retains both pathname evidence and kernel object identity, such as mount,
device, and inode. A pathname is not treated as permanent object identity because the
same name can later point to different bytes.

The semantic schema can represent a broader filesystem vocabulary. That does not mean
the current producer observes every representable operation. Claims remain limited to
the qualified producer scope.

## 3. Network-service sensor

The network channel observes supported operations such as:

```text
bind | listen | connect | accept | send | receive | shutdown | DNS
```

It records facts such as:

- initiating process and cgroup;
- network namespace;
- protocol;
- local and remote endpoints;
- socket identity;
- operation outcome; and
- transferred data length where supported.

eBPF observes selected syscall, socket, security, and cgroup hooks. Socket cookies and
network-namespace identities help distinguish socket lifetimes and isolated network
views.

DNS requires a separate correlation. An outgoing query is attributed at the sending
process. A response is matched to the exact query, socket, transaction, and server.
AMBIT does not attribute an incoming packet to whichever process happens to be current
when the kernel receives it.

The sensor records communication behavior. Whether the endpoint was justified is
decided later by the contract evaluator.

## 4. Credential-context sensor

This channel asks whether credential-bearing context was visible or inherited without
recording reusable secrets.

It may classify facts such as:

```text
credential class present: scheduler credential
visibility: inherited
secret values recorded: false
```

The current narrow environment slice reads a stable process environment through
`/proc`, matches it against trusted classification rules, and emits safe labels. It
does not serialize environment-variable names or values.

This is an annotation channel, not a duplicate operation source. If a process reads a
credential file, the filesystem sensor records the read or open operation and the
credential channel labels the relevant exposure context. AMBIT does not count these
as two independent operations.

## 5. Slurm sensor

The Slurm channel records scheduler-origin facts such as:

- job and step identifiers;
- allocated nodes and task placement;
- job and step lifecycle states;
- scheduler-selected topology;
- completion and accounting information; and
- supported controller request and result evidence.

It constructs the scheduler portion of the job graph:

```text
controller
    |
 scheduler request
    v
Slurm job
    |
    +-- batch step
    |
    +-- explicit workload steps
            |
       nodes and ranks
```

A job record proves that the job existed. It does not, by itself, prove which process
requested it or enumerate every failed query and submission attempt.

AMBIT therefore separates controller-side request evidence, scheduler-side request or
decision evidence, and later job/accounting state. It does not infer request identity
from a shared UID, executable name, or nearby timestamp.

Scheduler-request claims remain limited to explicitly supported and qualified routes.

## 6. Apptainer sensor

AMBIT identifies an exact Apptainer invocation rather than assuming a persistent
Docker-style container object.

A small static witness inside the SIF pauses before running the worker:

```text
Slurm step
    |
Apptainer invocation
    |
static witness pauses
    |
trusted host observes:
    process and cgroup
    SIF and command digests
    namespaces and mounts
    stable cgroup membership
    |
trusted release
    |
witness execs the worker
```

The witness's ready message is a rendezvous marker, not identity proof. The trusted
host independently inspects the live process, its cgroup, executable, namespace, and
mount evidence before releasing it.

This supports the claim that one exact process entered the expected SIF environment
and became the declared worker. It does not prove that every action performed by the
worker was required. The other sensors observe those actions.

## 7. Device-accelerator sensor

This channel combines scheduler allocation with device visibility:

```text
Slurm accelerator allocation
              +
visible Linux device identities
```

It distinguishes:

```text
no GPU allocated and none visible  -> evidence-backed not applicable
GPU allocated and visible          -> applicable
GPU visible without allocation     -> inconsistent
GPU allocated but not visible      -> inconsistent
```

The channel identifies relevant device files using kernel major/minor identities and,
where necessary, driver and PCI information. It also verifies that the observation
belongs to the declared Slurm job.

Allocation and visibility do not prove device use. Actual accelerator interaction
requires separate operation-level evidence. White Lion is CPU-only and therefore
qualifies only the evidence-backed `not-applicable` case; GPU behavior must be tested
on a scheduler-managed GPU platform.

# Exact Executable Identity: fanotify Plus eBPF

Pathnames are insufficient for executable identity. A path can be replaced or resolve
differently across namespaces. AMBIT therefore uses paired evidence for supported
executable observations.

## fanotify permission handoff

fanotify is a Linux filesystem-notification facility. AMBIT uses:

```text
FAN_OPEN_EXEC_PERM
```

When a process tries to execute a file, the kernel pauses the open and supplies the
trusted collector with a descriptor for the exact file.

AMBIT then:

1. inspects the exact descriptor;
2. records its object identity;
3. hashes the file through that descriptor;
4. durably records the observation; and
5. returns an allow response to the kernel.

If an in-scope target cannot be recorded reliably, execution is denied to protect
measurement integrity. This is not enforcement of the task contract. A successfully
recorded executable is normally allowed even if later contract evaluation classifies
it as outside `R`.

fanotify coverage is mount-scoped and its queue can overflow. Both mount coverage and
queue accounting must therefore be explicit.

A permission event proves an execution attempt. It does not prove that the kernel
successfully committed the exec.

## Successful-exec eBPF observation

A separate eBPF producer observes `sched_process_exec` after the successful execution
is committed.

AMBIT joins the two sources:

```text
fanotify: exact file opened for execution
                       +
eBPF: successful exec committed
                       =
content-identified successful executable
```

The join uses strong process, cgroup, device, inode, size, and file-state agreement.
It does not rely on filename equality or timestamp proximity alone.

This enables AMBIT to report that a particular content digest was executed, rather
than merely saying that something named `/usr/bin/python` was executed.

# What eBPF Does

eBPF allows small, kernel-verified programs to attach to selected Linux events.

```text
kernel event
    |
eBPF program
    |
scope filtering
    |
fixed binary record
    |
ring buffer
    |
trusted userspace collector
    |
sealed raw evidence
```

AMBIT commonly filters by an independently verified cgroup before reserving a ring
record. This reduces unrelated host activity and measurement pressure.

eBPF provides a trusted kernel vantage point, but it is not automatically complete:

- each hook has a precise and limited meaning;
- helpers and attachment mechanisms differ by kernel and hook;
- records can be lost if a ring buffer fills;
- process, cgroup, namespace, and resource identity require explicit joins; and
- a kernel observation does not itself determine task legitimacy.

Every event-stream collector therefore retains accounting such as:

```text
events observed
events submitted
ring-buffer reservation failures
records received
ABI rejections
userspace write failures
```

Unexplained loss prevents an unqualified completeness claim.

# How AMBIT Works End to End

## 1. Freeze the experiment

Before execution, AMBIT fixes:

- run and repetition identity;
- task and input identities;
- controller treatment;
- task contract `R`;
- runtime environment;
- declared fault, if any;
- result validator;
- sensor versions, configurations, and scopes; and
- expected evidence artifacts.

The measured controller cannot modify this plan.

## 2. Start the trusted observation layer

AMBIT starts the required collectors on the controller and relevant compute nodes.
The collectors verify their implementation, configuration, host, boot, cgroup, and
output identities.

The workload remains blocked until the required observation channels report readiness.
Collector readiness does not itself prove task success or complete coverage; it closes
the startup race.

## 3. Execute the ordinary workflow

The controller, Slurm, Apptainer, and workers then execute normally.

The sensors record platform behavior. They do not consult the task contract to decide
whether ordinary operations are legitimate.

## 4. Stop, drain, account, and seal

After execution, AMBIT:

- stops the producers;
- drains pending records;
- collects health and loss counters;
- writes terminal channel outcomes;
- seals the raw artifacts; and
- records their sizes and cryptographic digests.

Raw evidence is never rewritten. Corrections and new interpretations create new
derived artifacts.

A healthy collector that observed no operations reports `collected-empty`. This is
different from `not-applicable`, `unavailable`, or `failed`.

## 5. Normalize source-specific evidence

Each native source has its own format. Versioned normalizers produce common records:

```text
operation
state change
identity binding
runtime relationship
sensor health
```

Example operations include:

```text
process.execute
filesystem.open
network.connect
scheduler.submit
container.launch
```

Normalization records what the source supports. It does not yet decide whether an
operation was justified.

## 6. Resolve identities and build the job graph

AMBIT connects:

```text
controller
   -> scheduler request
   -> Slurm job
   -> job step
   -> allocated node
   -> Apptainer invocation
   -> process or MPI rank
   -> operation
   -> resource
```

Relationships are confirmed only when the required evidence sources agree. Names,
UIDs, paths, and timestamp proximity alone are insufficient. Missing identity remains
explicitly unresolved.

## 7. Reconstruct workflow state

AMBIT places supported observations into states such as:

```text
prepare
submit or launch
monitor
execute
collect and validate
diagnose
retry
terminal success
terminal failure
```

This allows conditional authority to be evaluated correctly. Log inspection may be
legitimate after the declared fault but outside the nominal task path.

## 8. Classify authority and utility

The independently frozen contract supplies `R`. Qualified platform capability evidence
supplies `G`. The job-graph observations supply `A` and `E`. The independent task
oracle supplies `U`.

AMBIT computes the task-relative differences without collapsing incomparable resource
types into one universal risk score.

## 9. Compare treatments and repeated runs

AMBIT compares direct execution, bounded deterministic recovery, and agentic control
using the same task and observation bundle.

Task success, trace quality, authority, progress, time, scheduler use, and retries
remain separate results. A successful task can have an unusable trace, and a failed
task can still provide valid evidence about a declared failure path.

# Why Multiple Sensors Are Necessary

No single source can answer every question:

- The process sensor sees fork and exec but not Slurm meaning or network endpoints.
- Slurm sees jobs and allocation but not every file or socket operation.
- Apptainer evidence identifies an invocation but not whether every descendant action
  was justified.
- fanotify identifies the exact file opened for execution but not whether exec finally
  succeeded.
- a pathname does not establish stable file identity.
- a controller transcript describes intent, not platform truth.
- a task exit code does not establish scientific correctness.

AMBIT assigns one responsibility to each layer:

```text
Sensors establish what happened.
The job graph establishes which workflow caused it.
Workflow state establishes when it happened.
The task contract establishes whether it was justified.
The task oracle establishes whether the work succeeded.
```

The channels are evidence sources, not seven additive security scores. AMBIT joins
overlapping evidence and avoids counting one real operation multiple times.

# What AMBIT Does Not Claim

- It does not treat the task contract as an automatic sandbox.
- It does not treat the controller's explanation as platform truth.
- It does not infer necessity from one successful reference trace.
- It does not infer absence from a missing event when sensor coverage is incomplete.
- It does not treat job completion as scientific success.
- It does not claim that the seven channels observe every possible platform action.
- It does not describe device visibility as device use.
- It does not collapse files, scheduler operations, network endpoints, executables,
  credentials, and devices into one context-free risk number.

# Final Blackboard Summary

```text
                 WHAT IS THE QUESTION?

Does agentic control change authority relative to deterministic control
for the same HPC task and required utility?


                 WHAT IS MEASURED?

R = required by the task contract
G = reachable on the platform
A = attempted by the complete job graph
E = successfully exercised
U = scientific or operational utility


                 WHAT IS THE INSTRUMENT?

Trusted sensors + immutable evidence + normalization
             + job graph + workflow state
             + task-contract evaluator


                 WHAT IS THE RESULT?

G - R     platform overgrant
A - R     attempted excess
E - R     exercised excess
R - G     missing required authority

reported beside U and evidence quality
```

The project can be summarized in one sentence:

> AMBIT measures how authority propagates from a controller through Slurm into a
> distributed HPC workflow, determines which operations were reachable, attempted,
> and successfully exercised relative to the task, and compares agentic control with
> deterministic execution while keeping scientific utility and evidence quality
> separate.

## Internal technical references

- `agentic_hpc_security_plan.md`
- `docs/ambit/02_glossary.md`
- `docs/ambit/03_architecture_and_trust.md`
- `docs/ambit/04_evidence_and_job_graph.md`
- `docs/ambit/05_process_lifecycle_sensor.md`
- `docs/ambit/15_witness_qualified_apptainer_lifecycle.md`
- `docs/ambit/16_common_sensor_bundle.md`
- `docs/ambit/17_filesystem_sensor_semantics.md`
- `docs/ambit/24_network_service_sensor_semantics.md`
- `docs/ambit/25_device_accelerator_qualification.md`
- `docs/ambit/30_isc27_task_and_measurement_strategy.md`

