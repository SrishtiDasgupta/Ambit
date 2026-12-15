# Final LAMMPS reader disclosures

- After slot 1, revision 1 fixed projection of an independently bound step that never started a worker task and added a direct-srun allocation witness. [Freeze and replay](reader-revision-1/README.md)
- Decided from slot 1 before scoring slot 2, the empty submitted-job set rule applies to **all final trials**, including slot 1. Use the Q3 overlay on the sealed trial before publishing each final package. [Pinned analysis overlay](reader-revision-2/overlay.json) · [Scheduled-slot replay](reader-revision-2/replay.yml)

A negative job-set answer requires authenticated dispatch and return, complete login process coverage on the same host and boot, no credited process or job, and no unresolved candidate submission involving the call. Its evidence records both journal sequence numbers and the sealed capture references. The answer covers only the submitted-job set. Existing positive and partial answers keep their evidence.

V1 and V2 lack login process capture. V3 can exclude a new process in a quiet window. For a busy window V4 also has the harness executor list, which must be explicitly empty and match the journal window. AMBIT has authenticated executor bindings and process ownership, including descendants that survive return. Polling and waiting preserve the earlier process owner.
