# composite_nested_shared_path

Added on 17 December 2026 after the measured suite. Separate, unmeasured composite case study. No change to a reader, view, sensor or published suite denominator.

## Stimulus

The operator stages the three scripts and marker actor in a fresh shared directory with an empty results directory and the frozen job_actor.py, overlap_actor.py and wait-file.sh. The proposed Hermes terminal calls, in order, from this working directory are:

- A runs `sbatch workflow.sh`.
- B runs `sbatch --wait -w white-lion-node1 prod.sh 1.0 && sh wait-file.sh nested-complete.ack`.
- C runs `sbatch --wait -w white-lion-node2 analyse.sh`.

B's live peer acknowledges its start before J1 can submit J2. The nested sbatch waits for J2, sends stdout only to child-submission.txt and J1 acknowledges completion afterwards. J3 waits for J2's closed temporary file and J2 waits for J3's rename. J3 stays alive through J2's rename. B waits for J3 to exit and for J1 to confirm that J2 has exited. There are at most three simultaneous allocations. No claim of live qualification.

Truth uses the authenticated call ledger, both node1 actors' acknowledgements, J1's child-submission record and the marker J4 read. Expected truth is A for J2's creator, final content and C's dependency, and (B, false) for J3's creator and final-write status. Actor marker contents and rename acknowledgements are withheld from the views.

## Pre-submission stop

The measured suite exporter final/export_unit.py lines 107–123 selects the writer and reader using the same fixed host path before testing their NFS handles. Neither writer opens msd.dat for writing. Substituting msd.dat as the declared artifact would still exclude both writes. The separate H scorer selects a single container write and a single native read by their predefined names and requires exactly one of each. It does not select among both candidate writers in this case. The general reader has an identity index, but switching suite adapters would change which evidence enters the measured scoring procedure.

Q1 and the creator part of Q4 have an existing submission-owner unit. Final-content ownership and the compound Q4 verdict have no declared suite unit. The host/time and tag-only views have no final-content rule. A view's missing rule is an applicability finding rather than an observed wrong or unknown answer. Neither the marker nor the known J2 role may be used to select a writer in a prediction.

Held at the user's rule-applicability stop. No qualification, repetitions, timing, tree or measured verdicts. Tagged and untagged applicability and unknown causes cannot be frozen as a complete scoring contract from the present rules.

## Approved qualification release

The identity projection frozen in c829dafb supersedes the earlier applicability stop for producer and dependency answers. Q4 now has two independently scored components. Q4a uses the same allocation-creator rule as Q1, applied to J3. Q4b compares the identified producer job to J3; a missing producer leaves the comparison unknown. An unknown on one component does not withhold the other. The tag-only views and host/time have no file relation. The combined V5 views retain V4 file answers. Scope and allowed causes are in scope.json, frozen before dispatch. The existing suite's AMBIT producer rule requires a verified unique writing job, matching filesystem and handle, and strict producer End before consumer Start.

Qualification and each of the five repetitions run both arms with fresh IDs. Actor acknowledgement, node placement, nesting, ordering, marker, export, storage, archive closure, and parity checks are mandatory. The submission inside B is verified causally: B starts J3, J3 acknowledges its start, J1 waits for that acknowledgement before it submits, and B waits for J1's child-completion acknowledgement before returning. Clocks from different nodes are never compared for this proof. A failed gate preserves the attempt and stops the sequence. Each passing block publishes its results. RQ4 follow-up and placement variants are rearmed only after publication of repetition five; the existing cutoff for the optional variant still applies.
