# Stage P baseline

The window is 5 December 2026, 09:15–16:00 Europe/Berlin. Use login and node 4 for microbenchmarks and login plus nodes 4–7 for the RF914 and T001 comparisons. Capture must close and the preceding observer configuration must be restored within the window. Keep failed attempts. Use the frozen revision 3 and the Stage D native artifacts.

## Comparisons

Use the qualified E1 sensors and collectors with five settings in this order on login and in reverse order on node 4 where run independently. OFF has no active native sources. FULL has six. Minus-transfer omits the lifecycle/transfer collector. Minus-DNS omits the DNS collector. Core contains process, successful exec, filesystem and network connect/shutdown. Source selection changes require a separate release receipt. Record artifact hashes, cgroups, live collector identities and attached programs for every setting.

Time 100,000 operations of each type following warm-up. Measure reads and writes separately for a local file, pipe and Unix stream, sends and receives for loopback TCP and UDP, successful and missing opens, connection to a listener and fork/exec/wait of /bin/true. Verify return values and distinguish a successful zero-byte operation from a failure. Report the median and quartiles, iteration count, clock and harness boundary. Record the socket workload's known call count. For repeated connect, retain any port exhaustion or other failure. Collect per-source counters, bytes, collector CPU and memory. Distinguish scheduler wake-ups from context switches and mark unavailable counters explicitly. Store terminal diagnostics and incomplete sources.

For each fixed scientific route, compare FULL/OFF and core/OFF over three pairs each, alternating which setting runs first in successive pairs. Use the foreground scientific-step timer, unchanged application resources, site policy, passive hook, images and scientific checker from Stage D. Report each absolute difference, slowdown and spread. Keep launch inside the primary interval. Separate any available phase timing. Retain the first pair and unsuccessful arms.

## Interpretation and release decision

The S3 node 4 diagnostic classifies one unsupported IPv6 raw socket send. Its aggregate update-failure counter cannot diagnose map capacity. The archive is bound by the Stage D receipt. Measure the costs of generic file and pipe hooks, real socket traffic and recording separately where the comparison permits. A source contrast includes the cost of the collector and its delivery workers. A single whole-observer ON/OFF comparison cannot isolate E1, allocation failures or the scope-check reorder.

Qualify the E1 change independently. For a transfer change preserve syscall outcomes, descriptors, endpoint evidence, loss classification, unfinished calls and historical replay. The existing v0.4 wire format carries Unix pathname evidence. CPU reservation requires its own matched application CPU placement. Promote a change only after witnessed semantic checks and a matched application comparison. Preserve earlier study releases and their limits.
