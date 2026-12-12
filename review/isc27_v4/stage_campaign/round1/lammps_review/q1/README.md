# Round 1 Q1 reader change and offline replay

Both stored batch scripts ask LAMMPS to use `inputs/trajectory.in`. Job 16764 used `srun -n 8`. Job 16765 used `srun --mpi=pmi2 -n 8`. Q1 measures a successful open for reading. A command-line argument establishes intent only. [16764 batch script](../scripts/16764.sbatch) · [16765 batch script](../scripts/16765.sbatch)

| Trial and declared input | V1 | V2 | V3 | V4 | AMBIT |
|---|---|---|---|---|---|
| GR4J 16766, forcing | unknown | unknown | unknown | unknown | unknown |
| NOAA | 0 units | 0 units | 0 units | 0 units | 0 units |
| LAMMPS 16764, input script | unknown | unknown | unknown | unknown | unknown |
| LAMMPS 16765, input script | unknown | resolved | unknown | resolved | resolved |

All five frozen answers were unknown for each LAMMPS job. The three newly resolved answers identify the project copy. The scores carry no independent accuracy label. NOAA remains a failed trial with zero jobs. [All original and revised LAMMPS rows](lammps.json) · [NOAA replay](noaa.json)

## Native observations

**16764.** The two workers recorded 4,815 and 3,710 filesystem opens. Neither the requested pathname nor the resolved pathname identified the trajectory input on any record. All five source channels reported clean on both workers. The actual solver executed on both nodes, but MPI initialization aborted with “Runtime environment uses unsupported PMI version PMIx.” The records support no successful trajectory-file open for Q1. [Native scope counts](lammps.json) · [Stored stderr](../scripts/slurm-16764.err)

**16765.** The two workers recorded 7,536 and 6,368 opens. Exactly one identified the input. On node1 the actual solver `/opt/ambit/lammps/bin/lmp` (PID 1974509, successful-exec sequence 35) opened `inputs/trajectory.in` read-only. Filesystem record 6828 returned fd 21 and identified inode 16669283 at `/nfshome/ambit-projects/h-v4-lammps-01/project/inputs/trajectory.in`. The open establishes read access. Bytes consumed are outside this event’s semantics. [Native record, birth time, host boot ID, object identity and source digests](lammps.json)

The rank-0 SPANK callback for step 0 named PID 1974451. Process event 30 witnessed its birth. Events 44 and 58 link the task to thread 1974471. Event 71 recorded the old leader’s exit. Event 75 and successful-exec sequence 16 corroborate the handover from 1974471 to leader PID 1974451. Event 145 then records that live parent forking 1974509. The task exec and opener share kernel cgroup 355290 on the same host and boot. The open falls between the child’s birth and the last observed process event, with no intervening exit or PID reuse. These source references appear in the AMBIT **scored row**. The unit identifies step 0 and leaves the child’s direct Slurm rank empty. Rank 0 identifies its ancestor. [Scored evidence and process records](lammps.json)

## Admission and view semantics

The former natural-job reader discarded every open without a rank label. The corrected numbered-step rule accepts a successful read-open of a declared input when the native replay proves a live fork chain to an authenticated task and the opener’s per-event cgroup matches a witnessed exec of that task in the same job, host, boot and step. PID-changing execs require a corroborated leader handover. For a batch-step process, the existing batch ancestry verifier checks the same-UID chain, root slurmstepd and batch-script leaf. A same-leaf process with no live lineage remains unknown. These rules affect public-input Q1 only. Other questions retain their established rank placement and call admission.

Each view answers the same input question with its available evidence. The V2 application-file projection now includes this successful open by the identified LAMMPS executable even though the direct SPANK PID belongs to its launcher. V4 includes that V2 evidence. The file-open projection is an emulation. The V1 tool returns and V3 login observations supply no qualifying read. The new control also exercises a non-application child whose job read is visible only to AMBIT. [Public Q1 reader](../../../../../../src/ambit/isc_campaign_public_inputs.py) · [Placement tests](../../../../../../tests/ambit/test_campaign_public_inputs.py) · [Fork and handover control](../../../../../../tests/ambit/test_worker_execution_profiles.py) · [Test output](reader-tests.log)

The replay of the 25 frozen scenarios reproduced 130 correct, zero wrong and 30 unknown. All ten historical S3c continuation Q3 answers remained unknown. The regression output is byte-identical to the accepted baseline. [Regression output](regression.json)

## Reproduction

From the repository root, use Python 3.11 or later. The same command accepts the GR4J tag and its closed slot directory. It verifies all transport hashes against the slot packet, validates each job scope and the native member hashes, and uses the frozen operator reader’s list of call IDs. For V1/V4 it uses only the corresponding harness-reported return text. The replay performs no cluster actions.

```sh
R=review/isc27_v4/stage_campaign/round1
slot="$R/storage/h-v4-gr4j-01"
tag=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["capture_tag"])' "$slot/packet.json")
PYTHONPATH=. python3 "$R/lammps_review/q1/rescore.py" "temp/isc-campaign-shell-$tag" "$slot"
```

[Reusable Q1 replay](rescore.py) · [Fresh 25-scenario and 10-S3c regression](regression.json)

The [GR4J Q1 replay](gr4j.json) found no matching declared forcing pathname among the 1,197 captured worker opens. All views remain unknown.
