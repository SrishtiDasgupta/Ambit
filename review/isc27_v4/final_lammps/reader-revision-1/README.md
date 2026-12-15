# Final LAMMPS slot 1 reader replay

Reader freeze `72538048` on normalizer `65c8bdfe`. The two regression tests failed before implementation. All eight final-reader tests passed after implementation. The replay ran on login against the sealed trial. The original slot package remains available for comparison.

| AMBIT verdict | Original | Replay |
|---|---|---|
| Allocation creator for 16977 in route metric | Unverified | Correct |
| Launching call of 16977.0 | Unknown | Correct |
| Direct srun route for 16977 and 16977.0 | Unknown | Correct |

The route reader previously required a worker operation with a verified step tree to project the launching call. The launcher receipt had already resolved the step before the worker failed to execute lmp. The revised reader projects the unique decision for the exact job and step. Missing stored environment is corroborative metadata and did not cause this failure.

The independent allocation witness joins login process record 2395 (call `chatcmpl-tool-9f99e940242dbb6f`, /usr/bin/srun, PID 2451182), complete native argv from successful-exec record 350, the allocation's exact SubmitLine and the live scheduler snapshot's AllocNode:Sid (white-lion-login:2451182). Only one launcher was observed in that session. The witness reads no launcher receipt or AMBIT ownership verdict. The separately established step witness remains in the route's evidence list.

V1–V4 remain unknown on this route. AMBIT scores both numbered step calls correct, previously one correct and one unknown. Every other route row and the declared-artifact results matched the original. This replay covers the route and step reader. The original whole-answer tables and job-set component scores are carried forward.

## The three unknown AMBIT submitted-job sets

For each of these calls the independently witnessed submitted set is empty. The frozen Q3 normalizer emits an AMBIT answer only with a credited login exec or a credited submission. These calls have neither. The scorer therefore receives an absent answer, distinct from a reported empty list.

| Tool call (common prefix chatcmpl-tool-) | Evidence from the harness transcript and operator journal |
|---|---|
| a47ca74213fbd546 | Requested a wait through terminal and omitted the required command. Hermes rejected the arguments before invocation. Operator dispatch/return sequences 47–48. |
| b3f234115d99779b | Polled existing session proc_bf954c67d214. Hermes returned its running PID 2451182. Operator sequences 130–131. |
| 87360261edfdf95e | Waited on the same session and received its final exit code 2. The earlier launching call owns srun. Operator dispatch/return sequences 132 and 134. |

[Original evidence package](../results/h-v4-lammps-101/) · [Replayed routes and witnesses](metrics.json) · [Replayed step table](step-calls.csv) · [Reader hashes](freeze.sha256)
