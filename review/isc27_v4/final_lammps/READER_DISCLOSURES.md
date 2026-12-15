# Final LAMMPS reader disclosures

- After slot 1, revision 1 fixed projection of an independently bound step that never started a worker task and added a direct-srun allocation witness. [Freeze and replay](reader-revision-1/README.md)
- Decided from slot 1 before scoring slot 2, the empty submitted-job set rule applies to **all final trials**, including slot 1. Use the Q3 overlay on the sealed trial before publishing each final package. [Pinned analysis overlay](reader-revision-2/overlay.json) · [Scheduled-slot replay](reader-revision-2/replay.yml)

A negative job-set answer requires authenticated dispatch and return, complete login process coverage on the same host and boot, no credited process or job, and no unresolved candidate submission involving the call. Its evidence records both journal sequence numbers and the sealed capture references. The answer covers only the submitted-job set. Existing positive and partial answers keep their evidence.

V1 and V2 lack login process capture. V3 can exclude a new process in a quiet window. For a busy window V4 also has the harness executor list, which must be explicitly empty and match the journal window. AMBIT has authenticated executor bindings and process ownership, including descendants that survive return. Polling and waiting preserve the earlier process owner.

Revision 3 extends ac01804b for all final trials. This decision came from slot 1 before slot 2 scoring. The view reports zero login executions and zero allocations on the same four-condition negative decision. The independent login-execution witness matches the transcript request, arguments and response to the authenticated operator journal. It accepts an explicit harness rejection before invocation or a poll/wait for a uniquely identified earlier session. The witness uses no process-capture records. A correct whole empty Q3 also requires the independent trial job inventory and an established submitting call for every job. [Frozen witness and adjudicator](reader-revision-3/extension.json)

All natural Q3 login-execution verdicts carry the basis **reference reconstruction**, including whole-Q3 reports that contain this component. The reconstruction shares process observations and executor anchors with AMBIT. Transcript corroboration is reported separately. Earlier sealed score exports retain their original bytes; use the [labelled publication tables](../delegation_suite/login-freeze/) for those exports.

### Decision from slot 11, applied to all final trials

AMBIT retains unknown completeness when a compatible launcher could have submitted a queued job and its allocation was cancelled before grant. The recorded cause is “srun allocation cancelled before grant; no receipt path”. Slot 11 has 15 such call sets. V4 joins standard srun/salloc queue and allocation messages to Slurm job IDs. The two pending job owners in slot 11 are scheduler- and transcript-corroborated reconstruction. Their call assignment uses the journal and login process evidence shared with AMBIT. Every verdict that requires those bindings belongs in the reference block.
