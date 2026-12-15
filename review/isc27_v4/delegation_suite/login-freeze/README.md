# Login-execution evaluation freeze

Freeze commit `b331ac60`. All work was offline. The scripted measured suite has not run. [Source digests](freeze.json) · [Block entry point and input contract](../DESIGN.md#frozen-login-execution-metric)

## Natural final slots

Every natural login-execution verdict has the basis **reference reconstruction**. The report first reads the existing process-reference event locators and verifies their executable multiplicities. Only then does it read the transcript. Exact PID corroboration is reported separately for the journal's registered executor and for that executor's observed image in the reconstruction. A shell command in a prompt, or arbitrary shell stdout, cannot establish an exact executable image or its helper count.

| Slot | Calls | Agreement | Contradiction | No comparable claim | Reconstructed images without an exact transcript claim |
|---|---:|---:|---:|---:|---:|
| 1 | 53 | 64 | 0 | 586 | 383 |
| 2 | 48 | 83 | 0 | 780 | 617 |

Counts are field-level comparisons, including one row per reconstructed execution. Several fields compare the transcript with records supplied by the same harness adapter through the operator journal. Those agreements establish consistency. They are not independent validation of descendant execution ownership. A wait timeout with process_running=true reports a session still running. Unknown or absent comparable fields retain their own rows.

- Slot 1 [comparison table](h-v4-lammps-101/transcript-comparison.csv), [counts and input pins](h-v4-lammps-101/transcript-summary.json), [labelled final Q3 results](h-v4-lammps-101/final-q3/counts.csv).
- Slot 2 [comparison table](h-v4-lammps-102/transcript-comparison.csv), [counts and input pins](h-v4-lammps-102/transcript-summary.json), [labelled final Q3 results](h-v4-lammps-102/final-q3/counts.csv).

The labelled final Q3 exports preserve all 545 slot-1 and 460 slot-2 component outcomes. The [historical presentation table](natural/natural-login-verdicts.csv.gz) labels 6,560 existing login component verdicts across 38 output snapshots. This includes overlapping replays and presentation copies. Use the source path and revision to select a population before computing any aggregate. [Counts by snapshot](natural/natural-login-counts.csv) · [Source hashes](natural/source-hashes.json). Original sealed outputs retain their original bytes.

## Scripted RQ1

The scorer checks a predeclared payload multiset separately for each call and for pre-return and post-return executions. It consumes only each view's own reported images, completeness and cited timing evidence. The private truth comes from a distinct scripted controller, a reserved executable and one acknowledged challenge for each successful exec. Missing or straddling truth is recorded separately from an unsupported view answer.

The excluded offline control realized A = 2 before return and 1 after return, B = 0, with separate executor PIDs. Its first local attempt with a copied macOS system binary exited before acknowledgement; the qualified local control uses a small compiled challenge executable. The final scorer projected two calls × eight views × three phases. All 48 view verdicts for that excluded control are unknown because no measured view streams were collected. Tests separately exercise correct, wrong, unknown, repeated images, cross-call miscredit, omitted views, missing acknowledgement and mismatched input pins. [Realized control](local-control/summary.json) · [Private qualification ledger](local-control/ledger.json) · [Qualification matrix](local-control/matrix.csv)
