# Stage G band diagnosis

Node1 completed two hours, six rotated blocks and **5,078 successful sample invocations**. All samples fell in the slow band, including the opening OFF window and every subsequent OFF window. The diagnostic therefore did not reproduce a fast-to-slow transition, and it could not compare PMU counters across the two bands or identify their cause. The evidence supports the inconclusive outcome for review. [Measurements and recovery tables](measurements.md)

## Outside-scope cost within the slow band

| Intervention | Pipe read delta | TCP send delta |
| --- | ---: | ---: |
| Detached collector runtime | +0.75 ns | +0.25 ns |
| Single no-op sched tracepoint | +0.25 ns | +1.25 ns |
| F2 DEFAULT attached | +84.75 ns | +226.25 ns |
| After F2 DEFAULT detachment | +1.25 ns | −1.50 ns |

Each delta is the median of the six differences between the intervention and OFF medians within the same block, using the plain workload runs. OFF medians were 399 ns for pipe reads and 3,159.5 ns for TCP sends. Attached DEFAULT was slower in all six blocks for both operations. OFF and attached DEFAULT had similar estimated guest frequency for each operation. Median instructions per perf invocation rose from 446.4 million to 557.3 million for pipe and from 2.759 billion to 2.908 billion for TCP within the observed slow band. These counts describe the additional attached cost within that band. The iTLB-load counter was unavailable on the guest. The raw counters retain iTLB misses and the requested supported PMU events. [Counter tables](measurements.md#perf-by-measured-band)

## Detachment

Both loops were back near their OFF medians by the first plain probes following verified return to baseline BPF inventory. Pipe probes completed within 0.16 s and TCP probes within 0.89 s of that verification. The collector close interval precedes those bounds and is recorded separately. The underlying slow band was already present before each intervention and persisted through the full recovery windows, including 350–357 seconds of post-DEFAULT measurements. Its persistence is right-censored. All 18 detach checks returned to the starting program inventory. The detached-runtime arm used the existing D1 adapter, which briefly attaches at startup and removes the links before sampling. Descriptor checks confirmed the detached state during the measurement.

The production runtime and the F2 release are unchanged. The seven selector-clock fixtures and 28 test markers are verified independently. E2b awaits review, with the per-node before/after pipe-read probe described in the addendum. [Test verification](test-verification.md) · [E2b addendum](e2b-review-addendum.md)
