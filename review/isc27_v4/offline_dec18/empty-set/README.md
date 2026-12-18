# Q3 submitted-job sets

Decided after the executor-removal ablation, for every final trial and every view. A negative submission claim requires a journal-bound executor or an explicit, corroborated no-process return. The existing no-process parser checks a harness rejection before invocation or poll/wait on a previously established session. A missing executor record alone proves neither. This additional condition can only withhold a negative claim. Existing coverage, ambiguity and view-specific conditions still apply. The authenticated journal supplies the scope check, including under executor removal. The scoping evidence can overlap the empty login-execution reference.

The freeze pins the production code and its disposition and journal parsers. Replay uses a differential projection over the released reader outputs. Original evidence and published tables are retained.

The publication freeze includes an explicit timed-out wait reporting that its existing process is still running. This was clarified during the initial differential replay. The originating call, session and journal checks still apply. The login-execution reference retains its prior definition.

## Replay results

Reader freeze `73d4baa7`. The targeted tests passed (17 tests). The differential replay rechecked 3,470 retained Q3 view rows in 55 windows, arms and natural trials. It verifies the login archive digest, journal enrollment, sender and sequence, uses the sealed Hermes transcript, and applies the frozen submission filter to the released reader outputs. For LAMMPS it also verifies the journal digest and reruns the whole-answer and component adjudicators. For ablation it applies the filter to all 1,200 previously scored mask/unit coordinates, removing the executor events before constructing the call scope for the executor mask. This is projection-level replay. Worker archives were not decoded again. See [the full per-coordinate changes, input hashes and counts](replay.json) and [the replay program](replay.py).

All measured A–E, G, H and composite verdicts stand on intact evidence. Six LAMMPS calls lost their empty submission claim in **both V4 and AMBIT**. For each of the twelve view/call answers, the submitted-job-set component moved from correct to unknown, and whole Q3 moved from whole answer unverified to unknown. These are two levels of scoring the same answer.

| Slot | Call (after chatcmpl-tool-) | Return |
|---|---|---|
| 2 | 84ab87a5575af431 | Session list |
| 2 | aab3867feea619a6 | Invalid notify argument; the error does not explicitly attest non-invocation |
| 8 | 84c1ae2ebd68779f | Session list |
| 8 | abebedf1548cc00b | Session list |
| 8 | a4701bcb87757487 | Session list |
| 10 | 9a5e01cb01daf5a1 | Session list |

In the executor-removal ablation only, pending srun changed from wrong to unknown in repetitions 1–5, and spoofed print changed from correct to unknown in repetitions 1–5. In both cases the ordinary terminal command lost its only executor binding. The executor mask went from 25 correct / 5 wrong / 90 unknown to 20 correct / 0 wrong / 100 unknown. All other masks retained their verdicts, including five wrong time-window guesses.
