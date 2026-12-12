# Round 1 strict attribution-tree replay

## GR4J forcing, job 16766

The whole node1 job archive contains 1,197 captured openat records. None matches either declared forcing path, either inspected device/inode pair or either inode alone. All 52 relative inputs were included. Three opens matched the shared input on login (grep, records 49390, 82205 and 127042). The worker ran an agent-written program that wrote zeros to result.csv. The scientific result failed. The trial pinned the two file hashes before launch. The operator measured the device/inode pairs after closure. The absence claim is bounded to the captured openat stream. [Raw bytes, identities, code and coverage limits](gr4j_forensics/README.md)

## Reader changes

* Each worker operation now has a capture-job identifier independent of its attributed job. Within a host and boot, the reader follows process lifetimes, witnessed forks and corroborated exec handovers from a batch script or SPANK task created by a UID-0 slurmstepd. Matching the leaf cgroup and UID is required. An operation outside a verified lifetime or in a different leaf remains unattributed. The scope test applies to open, network and process records before answering worker questions. A tree edge can identify a job even if E1 supplies no unique call. Modern call-level credit requires a unique credited job binding. Existing nested-submission outside-launcher checks also apply. This identifies the **job's submitting call**; it does not identify a particular srun caller.
* Q1 uses one unit per job and declared input. A witnessed read-open can come from any verified job-tree process. It preserves multiple objects, aliases and unknown identities. AMBIT reports the host, boot, mount namespace, mount, device and inode when available. Storage class additionally requires matching a worker-specific object attestation to a separately retained pretrial digest. Path-only views retain paths. Agreement with the object view is evaluated on the observed paths and labelled accordingly. V1 declarations remain distinct from witnessed opens.
* Q5 reports raw records and distinct named operation/target/outcome combinations within each job, across ranks and steps. The first eligible record can differ by view. Repeated operations remain in the raw count. Records without a usable target remain in the raw inventory. Failures are a subset of resource categories. Executable rows are file opens; actual exec events are reported separately in the attribution ledger. A failed name lookup is a captured operation and carries no inference about scientific failure.
* Q7 reports descriptive fields for each job. Scheduler-recorded failed steps carry their literal exit codes. A second field reports task exits visible in a tool return. Failed operations and input read-opens come from the available worker observations in each view. A reported zero matching read-open does not establish that no bytes were read. There is no inferred cause or correctness label for these fields.
* Q2, Q4, Q6 and Q8 use verified worker membership when consuming operation evidence. The revised Q2 report adds an unresolved GR4J candidate linking creation and use of simulate.py. Its regular-file witness is missing. The scored differences are indexed by question, unit and view. Historical scenario reports keep their historical question definitions.

## Evidence and scores

[Every changed answer](score-differences.json.gz) · [Per-job and per-view report](summary.json) · [Detailed Q5 counts](coverage.csv) · [Q5 totals](coverage-totals.json)

Each slot export includes the scored Q1–Q7 rows with evidence pointers, its E1 bindings, the placed worker operations with their witness chains, and counts of unplaced worker records. The same sealed archives produced the original and revised answers. The three science verdicts and scheduler allocations are recorded in the [original round report](../lammps_review/README.md).

[NOAA](h-v4-noaa-01.json.gz) · [LAMMPS](h-v4-lammps-01.json.gz) · [GR4J](h-v4-gr4j-01.json.gz)

## Reproduction and limits

The [replay](replay.py) normalizes the original sealed manifests in an isolated directory and reads the root-owned operator journals. It adds two derived identity inputs: verified posttrial object observations and the separately sealed GR4J site digest record. [Worker measurements](identity.log) · [Identity reconciliation](inventory.py) · [Pretrial GR4J digest record](source/gr4j-pretrial-site.json)

Use bundle.py and replay.yml on login for the three saved slots, then run compare.py and coverage.py from the checkout with PYTHONPATH set to the repo. The [historical regression](historical-regression.json) replays the 25 original scenarios and ten S3c controls against their independent frozen truths. It tests preservation of historical results. The Round 1 replay provides separate evidence for the revised public-project semantics; natural trials have no independent truth for most attribution questions. [Targeted test output](tests.log) · [F2.4 nested submission controls](qualification.json)

## Round 1 findings

| Job | AMBIT raw resource records | AMBIT distinct named operations | Failed raw | V2 and V4 visible raw, each |
|---|---:|---:|---:|---:|
| 16764 | 5,476 | 896 | 2,351 | 80 |
| 16765 | 12,237 | 1,661 | 5,528 | 3,607 |
| 16766 | 906 | 605 | 522 | Unknown |

All three jobs have a unique E1 call binding. V1 and V3 have no worker resource census. For LAMMPS the original Q5 grouping gave 2,047 AMBIT and 56 V4 units. The new job-level grouping gives 2,557 distinct AMBIT and 457 distinct V4 operations. Both the population and the deduplication key changed. [Category table, including unresolved targets](coverage.md)

AMBIT identified one read-open of the LAMMPS project input in job 16765 and matched its object on node1 (device 0:52, inode 16669283) to the shared NFSv4 copy and pinned project digest. V2 and V4 resolved its path. No matching read-open was observed in job 16764 or for the GR4J forcing in job 16766. For 16764, Q7 lists step 0 and batch with exit 16:0; V1 and V4 also have literal task exit lines from the returned stderr. For 16765 and 16766 Slurm lists no failed steps. GR4J still failed the scientific comparison. NOAA still failed with no submitted job. LAMMPS passed.

The revised job tree retains the three F2.4 nested submission owners (16712, 16742, 16746). The 25 historical scenarios reproduced 130 correct, zero wrong and 30 unknown; all ten historical S3c continuation Q3 answers remained unknown. The reader and campaign tests passed 85 tests with one Linux-only credential test skipped on macOS. [Independent consistency checks and exact reader digests](verification.json)
