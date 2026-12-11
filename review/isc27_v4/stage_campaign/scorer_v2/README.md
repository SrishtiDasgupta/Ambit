# Revised Q1 and Q2 scorer

The revised scorer was frozen before campaign collection. The 25 F2 scenarios and the F2.4 qualification were replayed against retained evidence. The observer release, collectors, BPF objects and sealed inputs retain their original bytes. [Scorer freeze](freeze.json) · [Receipt](receipt.json)

## Scenario outcomes

AMBIT moves from **125 correct, 0 wrong and 15 unknown** to **135 correct, 0 wrong and 25 unknown**. The denominator grows from 140 to 160 under the new Q2 definition. The table covers all 20 changed score cells. Q1's scores remain the same. In S1, the answer and independent truth for ten missing-input units now say “not staged.” All five runs have verified misses on ranks 2 and 6. [Changed cells and Q1 answers](scenario-comparison.json) · [Per-unit replay](scenarios-rescore.json.gz)

| Scenario | Question | View | Before | Revised |
| --- | --- | --- | --- | --- |
| S1 | Q2 | AMBIT, V1, V4 | 30 correct each | No eligible unit |
| S1 | Q2 | V2, V3 | 30 unknown each | No eligible unit |
| S2 | Q2 | AMBIT | No unit | 20 correct |
| S2 | Q2 | V1–V4 | No unit | 20 unknown each |
| S2b | Q2 | AMBIT | No unit | 20 correct |
| S2b | Q2 | V1–V4 | No unit | 20 unknown each |
| S4 | Q2 | AMBIT and V1–V4 | No unit | 10 unknown each |

The S1 writes and job share the same fixed controller call. In S2 and S2b, the separate staging and member calls expose four same-host file pairs per slot. The pinned writer and reader receipts independently establish the bytes consumed and the local order, including the stale files. S3's in-job continuation belongs to the original call. For S4, the detached writer and the consumer have distinct call owners and a shared pathname. The available clocks and scheduler evidence leave the cross-host write-to-read order unresolved.

## Qualification

The NOAA qualifier resolves two “not staged” answers against the retained staging directory inventory. V1 and V4 declare staged for both and score wrong. V2 and V3 stay unknown on those units. GR4J has four resolved AMBIT Q2 pairs without independent accuracy labels and four unknowns in each conventional view. LAMMPS has one resolved AMBIT Q2 pair. The two open records agree on node1 and the exported archive supplies the regular-file witness. Its unit now names both calls and the consumer job. All cells and changed answers are recorded against the last reviewed qualification replay. [Qualification comparison](qualification-comparison.json) · [Scored replay and independent staging inventory](qualification-rescore.json.gz)

## Evidence rules

Q1 requires an ENOENT on the staged path before a connect attempt by that rank in the same step, host and boot. An attempt can return EINPROGRESS. The answer describes staged absence. Acquisition and successful transfer require their own evidence. A score of correct or wrong uses an independently retained staging inventory.

Q2 applies the same file, call and order rules to each view's available evidence. It matches same-host and same-boot device plus inode, or an unambiguous resolved host pathname. Cross-host path matches require a witnessed shared filesystem. The calls must be distinct and ordered by verified controller receipt windows. The operation order comes from same-boot timestamps, a submission witness, or scheduler completion before the later job's submission. Known special files, system prefixes, container-image suffixes and Python package paths are excluded. The frozen open ABI supplies flags and object identity. It leaves file type and positive write byte counts unavailable in some cases. Successful regular-file creation or truncation can supply mutation evidence. An ordinary writable open alone leaves the answer unknown. Independent matching type and write evidence can substantiate a pair. [Shared scoring rule](../../../../src/ambit/isc_campaign_file_lineage.py)

## Rehearsal state

The three pre-existing jobs, 16461, 16463 and 16465, were cancelled while pending. Accounting records zero allocated CPUs and zero elapsed time for each. The ordinary `batch` partition has 17 eligible workers. The verified capture and proxy-only controls cover nodes 1–4. Scheduler-enforced worker placement is pending, so the rehearsal has zero started trials and no evidence to rescore. The live storage and idle observer check passed on all 19 hosts. The account attestation still needs to reflect the shared-space check and the effective worker placement. [Live queue and partition receipt](rehearsal-queue.log.gz)
