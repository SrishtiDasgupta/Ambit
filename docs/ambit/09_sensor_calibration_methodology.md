# AMBIT Process-Sensor Calibration Methodology

[Previous: Status and roadmap](08_status_and_roadmap.md) ·
[Documentation index](README.md) · [Project README](../../README.md)

This document defines how AMBIT will establish the operating envelope and observer
overhead of its process-lifecycle collector before using that collector in scientific
agent experiments. It is a measurement-validity study for one sensor on one
calibrated platform. It is not an agent benchmark, a task-suite result, or a claim
about every eBPF collector.

The process-lifecycle study is the first channel-specific calibration, not the
complete observation contract. The [common sensor bundle](16_common_sensor_bundle.md)
now fixes seven channels for every comparable run. Each concrete channel requires
its own correctness and loss calibration, followed by one composed bundle-wide
pilot. Workloads may change the events produced; they may not choose which channels
run.

## 1. Why this calibration is required

The process sensor transfers kernel events through a finite ring buffer. The trusted
collector must drain that buffer, validate each record, and write it durably. A run
can therefore lose evidence when events arrive faster than the collector can consume
them. Ring capacity and drain interval directly affect that risk, while aggressive
polling and large buffers have resource costs.

A single successful run proves functional composition only. It does not establish
that later experimental traces are complete at the event rates those experiments
produce. AMBIT therefore calibrates the sensor before choosing and freezing its
operational parameters.

The primary calibration asks:

> Under controlled process-event patterns on White Lion, where does the AMBIT
> process collector cease to produce complete traces?

A later, bounded supporting check asks whether enabling the selected collector
materially changes workload completion time. That check validates the measuring
instrument; it is not an authority metric or a second research question.

The intended outputs are:

1. a measured loss-free operating envelope for the tested platform and sensor build;
2. a justified ring-buffer capacity and drain interval for the pilot;
3. evidence that loss is detected and marks a trace failed rather than silently
   biasing results; and
4. a bounded estimate of observer overhead under the tested workload profiles.

## 2. Claim boundary

The calibration supports the statement that a named sensor build, kernel, BTF image,
host configuration, ring capacity, drain interval, and workload profile were tested
at stated workload intensities and achieved event rates. It does not support any of
these broader statements:

- all eBPF tracing is loss-free;
- the selected configuration is sufficient on every cluster;
- synthetic process creation reproduces every agent workload;
- a loss-free process stream makes other sensors complete; or
- the observer has zero effect on application behavior.

If the kernel, sensor ABI, collector, node type, or relevant operating parameters
change, the applicable calibration must be rerun or explicitly qualified.

### 2.1 Calibration epochs for the common bundle

Every channel plan freezes its producer version, configuration digest, and versioned
scope. Changing any of these creates a new measurement epoch for that channel. The
changed channel must be recalibrated before its runs can be pooled with an experiment.

The bundle-wide acceptance pilot must verify all seven terminal outcomes and must
distinguish:

- `collected` from `collected-empty`;
- evidence-backed accelerator `not-applicable` from collector `unavailable`; and
- complete zero-loss evidence from `failed` collection.

An unavailable or failed channel invalidates the run for authority analysis. A
healthy empty channel does not. CPU-only runs may qualify with an evidence-backed
`device-accelerator: not-applicable`; no always-on channel may use that disposition.

## 3. Experimental boundary

The first calibration changes only the process-lifecycle vertical slice:

```mermaid
flowchart LR
    W[Deterministic workload generator]
    K[Kernel fork, exec, exit tracepoints]
    B[Finite BPF ring buffer]
    C[Trusted AMBIT collector]
    J[Immutable JSONL stream]
    H[Terminal health counters]

    W --> K --> B --> C --> J
    K -. observed and submitted .-> H
    B -. reservation failures .-> H
    C -. received, rejected, written .-> H
```

Included in D062:

- configurable and recorded drain interval;
- deterministic stress generators;
- ring-loss boundary measurement;
- workload completion and elapsed time;
- a bounded, later collector-on/collector-off overhead check; and
- selection of the provisional pilot configuration.

Excluded from D062:

- LLM or other adaptive controllers;
- Slurm lifecycle integration;
- Apptainer behavior;
- filesystem, network, credential, or GPU sensors;
- runtime job-graph construction;
- task-authority contracts and classifications; and
- scientific comparisons between agent and non-agent conditions.

This separation prevents instrumentation tuning from becoming entangled with the
phenomenon the paper ultimately measures.

## 4. Independent variables

### 4.1 Workload profiles

The deterministic generator will produce three bounded event patterns:

| Profile | Pattern | Purpose |
|---|---|---|
| Sequential command | fork, exec, wait, then repeat | Approximates command-at-a-time controller activity and provides the easiest correctness case |
| Bursty groups | launch a controlled group, then wait for the group | Exercises short arrival-rate peaks that a mean rate would hide |
| Exec-heavy | repeated execution with minimal intervening work | Deliberately harsh transport case; a stress bound, not a claim that it is a normal agent workload |

For a successful sequential or burst run with `N` child operations, the independent
expected counts are `N` forks, `N` execs, and `N+1` exits, or `3N+1` total events.
The additional exit is the coordinator. Burst size changes arrival density without
changing this formula. For an exec-heavy run with `W` workers and `E` self-execs per
worker, the expected counts are `W` forks, `W*E` execs, and `W+1` exits, or
`W*(E+2)+1` total events.

Before any load sweep, these formulas are frozen and checked against the real sensor
with three small cases: sequential `N=3`, burst `N=5, B=3`, and exec-heavy
`W=2, E=3`. Each case uses its own exact-scope cgroup and stream. A mismatch is
investigated as a workload, tracepoint-semantics, or sensor defect; the formula is not
changed merely to fit the observed trace.

Every generator invocation must record its requested operation count, completed
operation count, start and end times, profile, concurrency or burst size, and exit
status. Expected kernel-event counts must be derived from a separately tested workload
contract, not inferred from the collector output being evaluated.

Descendant scope is the main sweep because later HPC workflows create process and
cgroup descendants. A smaller exact-scope confirmation checks that the selected
configuration is not accidentally dependent on descendant matching.

### 4.2 Collector settings

The initial candidates are:

| Setting | Candidate values |
|---|---|
| Ring-buffer capacity | 64 KiB, 256 KiB, 1 MiB, 4 MiB |
| Drain interval | 1 ms, 10 ms, 100 ms |

The command-line setting is `--drain-interval-us`. Its recorded semantic and JSON
field is `drain_interval_microseconds`. Accepted values are integers from 1 through
1,000,000 microseconds. Ring capacity and drain interval are protected collector
inputs and cannot be supplied by the measured agent.

The study will not blindly run a very large Cartesian product. It uses staged,
adaptive load search so repetitions concentrate near useful and failing boundaries.
At least one intentionally inadequate configuration must be included to verify that
the health counters and terminal status expose real loss.

### 4.3 Workload intensity and achieved rate

The generator does not claim to set an exact events-per-second rate: kernel and VM
scheduling affect how quickly requested work is produced. Sequential operation count
mainly changes duration. Burst size and exec-worker concurrency change arrival
intensity. AMBIT records those controlled inputs, then measures achieved event rate
and peak event density from timestamps.

Peak density is the maximum number of events in any sliding half-open monotonic-time
window `[t, t + width)`. AMBIT records maxima for 1 ms, 10 ms, and 100 ms. An event
exactly at the upper boundary is excluded from that window. This avoids dependence on
arbitrary clock-aligned buckets and makes boundary timestamps deterministic.

Intensity increases geometrically within each workload profile until one of these
stopping conditions is reached:

- a trace records ring reservation loss;
- the workload or collector fails for another diagnosed reason;
- a predefined safety/runtime ceiling is reached; or
- the tested rate is already safely above the later pilot's observed peak density.

The exact load schedule and safety ceilings must be fixed in the calibration manifest
before the repeated boundary runs. Adaptation chooses the next predefined level; it
must not silently redefine success after seeing a preferred outcome.

## 5. Measured outputs

Each run preserves both configuration and outcomes:

| Group | Measures |
|---|---|
| Workload | profile, requested/completed operations, duration, achieved expected-event rate, peak event density, burst size or concurrency, completion status |
| Configuration | sensor build digest, kernel/BTF identity, scope, ring capacity, drain interval, CPU placement |
| Kernel transport | events observed, events submitted, ring reservation failures |
| User-space pipeline | records received, ABI records rejected, events written, write failures |
| Artifact | terminal status, final/partial state, byte size, digest |
| Supporting overhead, D062f only | workload elapsed time and successful completion with and without collection; collector CPU time may be reported as instrument cost |

For a clean trace, the existing terminal equalities must hold:

```text
kernel observed
    = ring submitted + ring reservation failures

ring submitted
    = userspace received

userspace received
    = events written + ABI records rejected + write failures
```

Scientific runs may be called loss-free only when reservation failures, decoder
rejections, and write failures are all zero and the terminal record is `stopped`.
Expected workload counts provide an additional independent correctness check; the
sensor's own counters are not used as their own ground truth.

## 6. Staged execution plan

```mermaid
flowchart TD
    F[Functional check<br/>1 run per candidate]
    S[Screening<br/>3 repetitions]
    B[Boundary confirmation<br/>10 repetitions near transition]
    C[Chosen configuration<br/>30 loss-free repetitions per profile]
    O[Paired overhead study<br/>30 pairs per profile]
    P[Freeze pilot settings<br/>and calibration record]

    F --> S --> B --> C --> O --> P
    B -. loss at all practical settings .-> X[Stop and redesign or narrow claims]
    C -. any loss .-> B
```

### Stage 1 — Functional correctness

Run each candidate configuration once at a small load. Confirm workload counts,
stream structure, health equalities, permissions, cleanup, and that the new recorded
drain interval equals the actual collector setting. Configuration errors are fixed
before performance conclusions are drawn.

### Stage 2 — Screening

Use three repetitions at geometrically increasing load levels to locate broadly safe
and failing regions. Screening removes obviously unsuitable combinations; it does not
establish a final loss-free claim.

D062e2 implements screening in two bounded phases. Phase A uses only the expected
weak endpoint (64 KiB, 100 ms) and expected strong endpoint (4 MiB, 1 ms). It runs a
sequential `N=2048` sustained check, burst levels 16/64/256/1024 with operations equal
to burst size, and exec-heavy worker levels 4/16/64/256 with eight execs per worker,
each repeated three times. These labels are hypotheses; the results determine whether
they behave as expected.

Phase B uses the first burst or exec-heavy load where the weak endpoint shows any
detected loss and its immediately preceding load, then compares all 12 candidate
settings with three repetitions. It separately runs all 12 settings on the sequential
sustained check. If Phase A does not provide this bracket, Phase B is not generated
and the ladder is reconsidered explicitly. See
[screening campaigns](12_screening_campaigns.md).

Detected-incomplete traces are expected measured outcomes in screening and do not
stop the campaign. Unqualified evidence stops it. This screening-specific completion
meaning does not weaken the all-clean functional campaign contract.

### Stage 3 — Boundary confirmation

Run ten repetitions for configurations and loads around each apparent transition.
The boundary is reported as a distribution of outcomes, not a single maximum number.
A configuration that loses evidence intermittently remains outside the demonstrated
loss-free envelope.

### Stage 4 — Selected-configuration confirmation

The candidate selected for the pilot must complete 30 loss-free repetitions for each
workload profile at the chosen qualification load. Exact-scope confirmation may be
smaller but must be declared in advance. Any loss returns the setting to boundary
evaluation; it is not averaged away.

### Stage 5 — Observer-overhead study

For each profile, run 30 paired trials with collection enabled and disabled. Alternate
or randomize within each pair to reduce temporal bias from host noise. Pin the workload
to one virtual CPU and the collector to the other on the selected two-vCPU White Lion
node. Record scheduling and placement failures rather than quietly accepting them.

The overhead result is specific to White Lion's VM and CPU allocation. It estimates
observer cost for this deployment; it is not a bare-metal or universal performance
claim.

## 7. Analysis and reporting

Do not summarize stochastic runs with means alone. For duration, rate, and the
supporting overhead check, report at least median, interquartile range, 95th percentile, and
maximum. For completeness, report:

- number and fraction of runs with any loss;
- loss amount in each affected run;
- which health boundary failed;
- first workload-intensity level and achieved rate at which loss appeared; and
- all outliers rather than deleting them without a preregistered technical reason.

Plots should show individual runs wherever readable. Boundary plots should keep ring
capacity, drain interval, profile, controlled intensity, and achieved rate visible
rather than collapsing them into one score.

The calibration distinguishes three outcomes:

1. **clean:** workload completes, terminal status is `stopped`, all loss/error
   counters are zero, and expected counts agree;
2. **detected incomplete:** loss or rejection is recorded and the stream is sealed
   `failed`; and
3. **unqualified:** no trustworthy terminal evidence exists, such as abrupt death or
   an unpublishable partial artifact.

Only the first outcome may support an experimental authority measurement. The second
demonstrates useful failure detection but cannot support a completeness-sensitive
scientific result. The third must be retained and reported as an infrastructure/run
failure.

## 8. Configuration-selection rule

The pilot setting is selected by rule, not by whichever result looks best. It must:

1. produce zero loss in all 30 confirmation repetitions for all three profiles;
2. have a demonstrated event-density margin above the later deterministic pilot's
   observed peak burst and sustained rate;
3. avoid materially perturbing workload completion time in the bounded supporting
   overhead check; and
4. remain fixed across experimental controller conditions.

Use the smallest qualifying ring capacity and the longest qualifying drain interval
unless the next safer setting has negligible cost and materially increases margin.
That final trade-off and its numeric threshold must be recorded before selection.

After the deterministic Apptainer pilot, compare its actual peak event density and
burst structure with the calibrated envelope. If the pilot lacks sufficient margin,
recalibrate or increase the fixed setting before any agent experiment. Never use a
successful low-rate calibration to qualify a higher-rate scientific run.

## 9. Reproducibility artifacts

The calibration release must retain:

- the frozen calibration plan and candidate settings;
- workload-generator source and build digest;
- collector and BPF-object digests;
- White Lion node, kernel, BTF, boot, and relevant configuration identity;
- per-run immutable process JSONL and workload records;
- CPU-affinity records and the bounded overhead observations from D062f;
- a machine-readable run table including failed and incomplete trials;
- analysis code and derived tables/figures; and
- the final setting decision with the exact selection rule applied.

Raw artifacts remain immutable. Corrections to analysis create a new derived result
and preserve the input digests.

## 10. Threats and limits to carry into the paper

- Synthetic generators cover controlled event shapes, not the full behavior of an
  adaptive agent or an HPC application.
- VM scheduling noise may widen performance distributions and makes overhead results
  deployment-specific.
- Expected event counts depend on the generator contract and kernel tracepoint
  semantics; both require independent tests.
- CPU pinning improves repeatability but differs from every future Slurm placement.
- Loss can occur in future sensors at boundaries not covered by this process-sensor
  study.
- A 30-run zero-loss result is empirical evidence within a tested envelope, not proof
  that loss is impossible.
- Changes to kernel, BPF program, collector, storage path, or node class may invalidate
  the envelope.

These limits are part of the result. They must not be hidden behind the phrase
“negligible overhead” or a single average.

## 11. Implementation sequence

D062 proceeds test-first in narrow checkpoints:

1. **D062a — implemented and White Lion verified:** make drain interval a validated
   trusted input and record it in every immutable context;
2. **D062b — real-sensor White Lion verified:** define and test deterministic
   stress-workload contracts, then confirm the three frozen small-case formulas
   against clean real-kernel traces before implementing the runner;
3. **D062c — implemented and White Lion verified:** implement a manifest-driven calibration runner;
   D062c1 froze the platform-independent records and D062c2 implemented canonical
   JSON plus the fake-executor-tested immutable assembler; D062c3a implemented the
   dedicated readiness contract; subsequent portable work froze distinct target and
   workload cgroup provenance plus sealed collector/workload diagnostic streams,
   and implemented the pure semantic validator and privileged Linux executor;
4. **D062d — White Lion verified:** validate loss detection using an intentionally
   inadequate setting;
5. **D062e — implemented and White Lion verified:** D062e1 completed the 36-run
   functional campaign; Phase A completed 54 screening runs; Phase B completed its
   frozen 180-run boundary matrix with 171 clean and nine detected-incomplete traces;
6. **D062f — pending:** execute a separately designed paired-overhead study only if
   the paper needs an observer-cost claim; CPU time and peak memory are not authority
   measurements; and
7. **D062g — pilot setting frozen:** the source-bound rule selected 256 KiB with a
   100 ms drain interval. Preserve the derived report and reopen qualification if a
   later workload or platform loses evidence.

Each checkpoint follows the repository rule: agree, write tests or semantic fixtures,
observe the intended red failure, implement the smallest cohesive change, run focused
and broad regressions, and update documentation and recovery notes.

### 11.1 D062c1 schema boundary

The implemented calibration cell contains only facts that must be fixed before one
collector-enabled run: calibration stage, deterministic workload shape, scope mode,
ring capacity, drain interval, distinct workload/collector CPU placement, timeout,
and the independently derived expected fork/exec/exit counts. It deliberately omits
run identity, node identity, component digests, and artifact paths because those
belong to the generic run plan, runtime evidence, or manifest.

The validation result records the run identity and cell digest, whether the workload
completed, observed event counts, the complete-trace time span, fixed-window peak
counts at 1 ms, 10 ms, and 100 ms, and machine-readable failure reasons. Its three
dispositions are:

- `clean`: complete metrics, completed workload, and no validation failure;
- `detected-incomplete`: trace metrics exist, but one or more explicit completeness
  checks failed; and
- `unqualified`: trustworthy complete trace metrics are unavailable and the reason
  is retained.

The schemas contain no authority classification and no CPU-time or memory-overhead
measure. D062c1 also does not execute commands or create files. Those responsibilities
remain outside the immutable domain records.

The D062c2 directory lifecycle, evidence roles, sequence, invariants, implemented
boundary, and remaining Linux work are specified separately in
[calibration runner and artifacts](10_calibration_runner_and_artifacts.md).

For exact-scope cells, the collector target and workload placement are the same
cgroup. For descendant-scope cells, the workload is placed in a strict child of the
collector target. Both paths and numeric identities are recorded and cross-checked.
This is a validity condition: merely selecting the descendant filter while running
the workload in the target would not test descendant capture.

### 11.2 Semantic validation boundary

The implemented validator is read-only and platform-independent. It strictly decodes
the workload JSON and process JSONL, then checks:

- the recorded workload request and formula against the frozen cell;
- process-sensor context against the cell and execution provenance;
- exact or descendant target/workload placement;
- every event's cgroup identity against the workload placement;
- continuous event sequence beginning at one;
- observed fork, exec, and exit counts against the independent formula;
- exactly one coordinator exit;
- terminal status and loss, ABI-rejection, and write-failure counters; and
- event span plus sliding 1 ms, 10 ms, and 100 ms peak counts.

A syntactically valid zero-event stream retains zero-valued metrics and becomes
`detected-incomplete` when it contradicts the workload formula. Malformed or
unsupported machine evidence cannot support trustworthy metrics and becomes
`unqualified` with `evidence-decode-failed`. This is intentionally distinct from
`decoder-rejection`, which means the collector rejected a kernel ABI record.

Cleanup, timeout, collector lifecycle, artifact publication, and before/after BPF
inventory checks are supplied as explicit trusted executor failures. The validator
combines them with evidence-derived failures; it does not pretend they can be inferred
from JSONL.
