# Thread-group process identity in the campaign reader

The process key uses host, boot, TGID and the observed birth of that thread group. Fork records identify the creator and the new task. A later event identifies the actor’s TID and TGID. A nonleader exec explicitly identifies both the former TID and the resulting leader PID. The reader follows these identifiers across exec and preserves the original process birth. The exiting leader and surviving thread must belong to the same group incarnation. An intervening PID reuse or a contradictory membership stops the join. The process capture records no literal `clone_flags` field. [Process model](../../../../../src/ambit/isc_campaign_process_groups.py) · [Event fields](../../../../../src/ambit/schemas/process_sensor_records.py)

On login, call ownership follows the group’s creator chain to the operator’s executor binding. On workers, the same handover check is required alongside the existing Slurm job-tree, UID, leaf cgroup and successful-exec witnesses. A positive handover is independent of the executable name. [Campaign normalizer](../../../../../src/ambit/isc_campaign_v4_normalize.py) · [Worker tree](../../../../../src/ambit/isc_campaign_worker_tree.py)

## Round 1 control

Call `chatcmpl-tool-9d20d0c1352260e9` ran on login. Process record 377 witnessed thread 2078878’s creation. Record 383 observed it with TGID 2078870. The leader exited in record 393. Record 395 paired former TID 2078878 with PID 2078870 at exec. The five successful executions recovered in this call are records 53–57, corresponding to process records 395, 405, 428, 431 and 456. All twelve successful-exec records 48–59 precede return. [Raw-field projection with source digests](round1-call.json) · [Positive and negative controls](../../../../../tests/ambit/test_campaign_process_groups.py)

## Worker audit

All four worker transport digests were checked for each LAMMPS trial. Allocation and available replay were determined separately for each job and host. Every observed nonleader exec was into the Apptainer starter. In rounds 1–3 the earlier worker reader already credited every traced fork, successful exec and open associated with these handovers to the job’s submitting call. Open counts include attempts and do not establish bytes read. [Per-job and host records, including process sequence, old TID and PID](workers.json) · [Audit](workers.py)

| Round | Jobs | Worker handovers |
|---|---|---|
| 1 | 16764, 16765 | Eight each, four on node 1 and four on node 2 |
| 2 | 16768, 16769, 16771, 16773 | Eight each on node 1 |
| 2 | 16772 | Zero in the retained node 1 trace |
| 3 | 16783 | Cancelled before allocation |
| 3 | 16784, 16785 | Eight each on node 1 |
| 4 | 16794, 16795, 16797 | Cancelled before allocation |
| 4 | 16796, 16798 | Both allocated node 1. Both job-host archives missing from the sealed packet |

The 64 witnessed transfers account for 320 successful executions and 50,947 open records including the handover executables. Nodes 3 and 4 had no LAMMPS allocations in this population. Job 16773’s worker trace closed after 248.94 s of its 352 s allocation. Its counts cover the captured interval. [Round 2 coverage](../../round3/README.md) · [Round 4 closure evidence](../h-v4-lammps-04/packet.json)

## Historical qualification and reproducibility

The regression replays the 25 frozen scenarios and the ten S3c continuations. The per-case output matches the strict-reader baseline byte for byte. The 25 scenarios give 130 correct, zero wrong and 30 unknown. All ten historical S3c continuation attributions remain unknown. [Per-case regression](regression.json) · [Portable campaign tests](tests.log)

The final offline bundle overlays the process model on reader `65240bdb`. This keeps the concurrent NFS work out of the comparison. The bundle SHA-256 is `c97edc43e9da35e54272b632b35d6f460f96594001fc9c407eac63ca9677c400`. The trials were replayed against sealed captures and operator journals, with outputs in a separate directory. [Build](bundle.py) · [Replay](replay.yml) · [Run log](final-replay.log)

## Rounds 1–3 rescoring

Across 3,160 question/unit/view rows, two answer values changed. Both are Q3 for the same round 1 LAMMPS call. AMBIT and V4 each gained the same five pre-return executions, going from seven to twelve. Both labels remained resolved. Job submissions, every other answer value, worker placement, rank, call owner and scientific result were unaffected. The corrected AMBIT lists match the independent process record for each call in all nine trials, totalling 1,550 login executions, including 189 after return. Round 1 LAMMPS went from 281 to 286 credited login executions. [All nine scores](scores/) · [Before and after, including unchanged trial totals](changes.json) · [Independent per-call comparison](compare.py)

Across the 64 worker handovers, all 2,279 traced forks, 320 successful executions and 50,947 open attempts already had unique call credit. These totals use the original worker reader’s actual placement and call owner for each source ordinal. [Worker records](workers.json)
