# Matching the cost of expressing the two NOAA input routes

**Proposal for the next Hermes interface.** The profile-A controls fetched
the same two absent dates while reusing the same six project files. The
worker route used two fixed terminal calls in job 14868. The login route
used four in job 14869. Both passed. Those controls establish the
interface asymmetry. They do not establish its effect on model behavior.
The first A–D block has also run under that pinned interface. Keep every
assignment, failure and qualification receipt under its original version.
[Fixed controls and opening block](75_hermes_harness_qualification.md)

## Interface change

Give either route the same minimum number of terminal calls. Let the agent
compose explicit preparation commands with the ordinary shell convention
`&&` in one foreground tool call. Keep job submission a separate call for
both routes. The two examples below describe the same workload and initial
state as the fixed controls. Each line is one terminal call. The input
names are abbreviated for readability.

| Route | First call | Second call |
|---|---|---|
| Worker fetch | Prepare the job with six project paths and the two archive URLs. | Submit the prepared job. |
| Login fetch | Fetch May 3 to an explicitly named staged path `&&` fetch May 7 to its staged path `&&` prepare the job with six project paths and those two staged paths. | Submit the prepared job. |

Support the same composition rule for any permitted mix of explicit copies,
fetches and preparation. Preserve individual calls for agents that choose to
inspect an intermediate result. Keep source and destination explicit and
execute commands in the requested order. On failure, return that command's
status and diagnostic, preserve earlier successful transfers, and identify
the remaining commands as unexecuted. Replaying a tool call must preserve
its original effects and the existing uncertain-outcome handling. Use the
existing confined operations and their permissions throughout.

## Evidence and checks for the implementation session

1. Give each executed command an ordinal under the original Hermes call
   ID and its own execution interval, status, and source references. Extend
   replay and cost accounting to handle several transfer receipts per call.
   Count model proposals, site commands, actual transfers, digest reads
   and accepted jobs in their respective units. Keep old replays readable.
2. Run matched fixed routes against the same dates and checker. Both must
   complete in two terminal calls. Verify the two fetches on the specified
   host and the worker input objects. Test a middle-command failure, a
   retried call after a partial result, and the existing lost-submission
   control. A bulk-download command by itself would still leave three
   login-route calls versus two worker-route calls.
3. Record remaining interface differences such as prompt examples and
   command length. Equal call counts remove one imposed difference. The
   extra site operations used to stage a file are part of the measured cost.
4. Freeze a new version, bundle, and assignment IDs before collecting fresh
   interleaved A–D trials. Disclose that this change followed the first
   block. Estimate the new policy deltas within the new interface. To
   estimate the effect of the interface revision itself, interleave the
   two versions prospectively under the same profiles and initial state.

This proposal covers implementation and qualification in the new version.
The evidence above comes from the single-command interface.
