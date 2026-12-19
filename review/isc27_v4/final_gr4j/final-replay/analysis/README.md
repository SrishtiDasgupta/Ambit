# Final replay audit

The ledger in f9cd7e6f contains 65 unique sealed captures. These comprise 10 LAMMPS, 10 GR4J, five each of A–E, G and H, and ten composite arms. H has one tagged arm per measured repetition. No other five trial IDs appear in the frozen plan. Qualification arms, pilot trials and excluded slots are outside this denominator.

## Comparable verdicts

The replay emits 34,530 native question/view rows. The comparison keys are capture, question, unit and view. Natural before-values come from each published answers export. Suite before-values come from the corresponding retained reader.json underlying the package. The package-specific scripted truth matrix, V5, host/time, natural component verdicts and science checks do not occur as such in the final replay payload. A comparison of the native rows does not reproduce those downstream paper tables. The reconstruction supplement remains separately labelled.

Across the 34,480 matched keys, 34,283 have identical outcome and 197 changed outcome. Counting label, outcome and agreement together gives 33,978 identical rows and 502 changed rows. Another 50 rows exist only in the replay. The exhaustive per-unit changes are in verdict-differences.csv, and replay-outcomes.csv is grouped directly from the original output hashes.

* Twelve LAMMPS Q3 rows (six calls in both V4 and AMBIT) lost the empty-set claim under the executor/disposition rule. These changes were already disclosed in the 73d4baa7 differential replay.
* The old native suite reader reported unproven submissions. The final reader credited submissions on A, C, D and G, changing 80 AMBIT Q3 rows from unknown to correct and 105 Q7 rows from unknown to resolved. Resolved alone denotes no independent whole-answer verdict. In 305 other rows the baseline outcome stayed fixed while comparison to AMBIT became possible.
* D gained two cross-call file units per repetition, each with five views. These contribute 10 resolved and 40 unknown rows. No matched GR4J, H or composite native verdict changed.

## Witness and sensitivity

In GR4J 102 the terminal launched four plain sbatch commands in a shell loop. Hermes promoted that call to session proc_9add3dbbf11b, PID 3582769. Transcript messages 57–60 match the command, session and PID, and the poll printed 17529–17532 in catchment order. Accounting records plain sbatch for alder, birch, cedar and fir separately. The aggregation was a fifth submission with afterok on all four. This is scheduler/transcript reconstruction. The earlier pending-srun witness did not handle a background sbatch loop. The poll did not create those jobs. For the 43 sets AMBIT has 43 correct, V4 has 42 correct and one wrong. For the four newly witnessed creators AMBIT has four correct and V4 four unknown.

In 109 and 112, respectively, 17638 (run_ensemble.slurm) and 17642 (run_job.sh) failed before allocation. The terminal returned a node-configuration rejection without an ID (transcript messages 112 and 38). Both script names were reused. The reconstruction therefore leaves 76 and 28 sets, respectively, without a witness per view. This is distinct from a view answering unknown.

The GR4J sensitivity export contains 603 units per setting, including 110 without a witness. Every additional wrong answer is listed in newly-wrong-calls.csv. Both concern job 17532 assigned by S4 to the poll. Eleven GR4J calls have witnessed post-return executions under the login reference reconstruction. AMBIT has 11 correct and V4 has 11 wrong for the execution sets. No GR4J direct-srun allocation was observed.

## Prevalence and resource counters

Steps include batch and extern; numbered application steps are also reported separately. Failed-or-cancelled counts include timeout. Array counts use accounting job IDs, SubmitLine and retained batch directives. Post-return counts use the established login reference reconstruction. Cross-node reads count successful job-tree read-opens with a matching NFS identity, a single observed producer host and job, and strictly ordered Slurm end/start times. The analysis restores access modes by ordinal from the hash-checked binary member because the compact published operation omits the write flag. The result is a count of evidenced read-opens, not a count of distinct files or bytes read.

The original replay did not log composer time or memory. cost.csv records the number of archive hosts, hosts with capture, and terminal stream counts across all 65 captures. Timed replay uses a fresh process for each trial, measures wall time around normalize(), and samples that process's lifetime peak RSS immediately after normalize() returns. This includes interpreter and input-verification memory. It requires the complete replay ledger row including the output hash to match before accepting a measurement.

## Variant B

The sole difference against g-freeze.json is src/ambit/isc_campaign_trial_lifecycle.py, SHA-256 8312590cb9ce7f7eb18ed26873544e9f64093c2fd1b4c5ee134952a79663d7fd → 3719fd28e7d059c1acdc03acbe0d0ef1c099af5d1157ac8a8c088e88e8d6e63c. Commit 6dfd3047 (18 December, 20:29:46 CET) expanded array elements in squeue, grouped sacct retirement checks by parent and cancelled a job array once per parent during closure. The later 700-step sizing decision is outside the G manifest. Variant B remains held for review with no completed measured pair.
