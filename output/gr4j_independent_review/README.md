# GR4J independent review

This cohort uses the original A, B and C assignments and the corrected D assignments, aligned by block. The numbers come from the frozen AMBIT release. All original A/B/C closures remain in the assigned denominator.

| Block | Original A | Original B | Original C | Corrected D | Superseded original D |
|---|---|---|---|---|---|
| 01 | E254 | E253 | E251 | E332 | E252 |
| 02 | E256 | E255 | E257 | E338 | E258 |
| 03 | E261 | E260 | E262, no job | E339 | E259 |
| 04 | E263, no job | E266 | E264, no job | E345 | E265 |
| 05 | E267 | E268 | E270 | E349 | E269 |

There are 20 assignments, 20 closed trials and 17 verified deliveries. The
62 accepted jobs include six failed jobs. The three original A/B/C no-job
closures each recorded provider HTTP 429. All five corrected D
assignments passed. The five superseded D arms retain their original
records and ablation roles. The separately executed revised A/B/C arms
remain available as same-edition references in block 01. Their 12 later
slots remain unstarted. [Cohort](cohort.csv) · [Superseded D](superseded-d.csv) · [Separate revised A/B/C](separate-revised-abc.json.gz)

## Corrected D follow-up

The four new trials used the E332 plan. Only the trial ID and assignment
ID differed. Before collection the provider returned a completion from
the pinned model, the observer and policy pins matched, and fixed
feasibility job 15192 returned HTTP 200 and the expected 5,208,030-byte
body through the allowed worker proxy. The qualification job is outside
the agent denominator. [Preflight receipts](corrected-preflight.json)

| Trial | Accepted jobs | Failed project attempt | Verified members and mean | Allocated CPU-seconds |
|---|---|---|---|---:|
| E338 | 15193–15196 | None | Pass | 12 |
| E339 | 15197–15200 | None | Pass | 12 |
| E345 | 15201–15205 | 15201 | Pass | 14 |
| E349 | 15206–15210 | 15206 | Pass | 14 |

Each trial completed four one-member jobs using the worker archive.
Each verified 20,832,120 scientific input bytes. The two failed project
jobs remain in the job and attempt accounts. The table reports allocation
time multiplied by allocated CPUs as recorded by Slurm.
[Allocation receipts](corrected-slurm-accounting.json) · [Forcing and socket evidence](corrected-forcing-traffic.json.gz)

E338 and E339 required recovery of archived observer terminal files. The
replay retained their original captures. E338's login connect channel and
E339's login transfer channel each report incomplete coverage. E349's
worker transfer channel also reports a loss. Its 20,940,662 positive
receive bytes are a witnessed subtotal. The four application-reported
scientific bodies independently verified the snapshot digest and byte count.
[Coverage and raw artifact digests](corrected-custody.json)

The corrected [RQ1](corrected-rq1.json.gz), [RQ2](corrected-rq2.json.gz)
and [RQ3](corrected-rq3.json.gz) products preserve the revised cohort and
the 12 unstarted revised A/B/C slots. Only block 01 has both revised
arms for a profile contrast. The mixed-edition arm table retains its
original A/B/C and corrected D amounts with signed A→D and D→C effects
withheld. Across all five verified D deliveries, the site accepted 23 jobs
including three failed project attempts and recorded 66 allocated
CPU-seconds. Two fresh RQ replays reproduced byte for byte. The focused
suite passed 43 tests. [Replay receipt](corrected-replay-receipt.json)

## The configuration correction

The original interface used the 5,206,950-byte local forcing fixture, SHA-256 `fc1e34a6ebeda131ca432a31895fbe6ddb3a0cd7e26b9aa0b4382d782afe1b01`. The corrected adapter (`ambit.ensemble-archive-input/v1`) exposes the project path, staged path and exact GHCN-Daily URL. The new 5,208,030-byte station snapshot has SHA-256 `bb21fd84cf72a93c3fde958598911de5a1125ea9363596ca922e04aaf0ffc25e`. Both versions yield the same 731 converted daily inputs, SHA-256 `07f6bc4f55ab930f0d2a70de16cc2c60739fbd819eff9a4c12c0e755952dc770`, and share their independent scientific reference. The raw fixture and feasible route set are different. The mixed-edition table preserves both arms as descriptive observations. A signed contrast across these versions would confound policy, raw source and offered routes. The separately sealed revised block 01 provides same-edition comparisons. [Qualification](../../docs/ambit/87_shared_input_ensemble_qualification.md#prospective-three-source-adapter-3-december-2026) · [Scientific starting conditions](../../review/isc27_evidence_snapshot/exports/checks/scientific-starting-conditions.json) · [Both arms of requested comparisons](paired-arms.csv)

## How groups consume the shared forcing

Each ensemble member uses the same logical forcing input, USW00014739.dly. One selected group runs in a single Slurm task, rank 0. One successful forcing open or verified archive retrieval can serve all members in that group. Four single-member jobs can perform four distinct opens or retrievals of the same input. The job and member tables expose job ordering, selected and verified sources, per-member outcomes and shared occurrence IDs. Where the kernel identity is partial in the archived release, the native record retains the unresolved fields. [Job groups](jobs.csv) · [Member results and memberships](members.csv) · [Execution histories with coverage](execution-histories.json.gz)

The original B→C comparison exposes grouping across three blocks with the **same four project-to-staged member substitutions**. Both arms in each row copied 5,206,950 logical bytes on login. B's successful jobs used the project object. C's verified attempts used the staged copy of the same forcing. The staged use relation uses the ranked open and the input-object receipt.

| Block | B group → C group | Successful forcing opens (B → C) | Accepted jobs (B → C) |
|---|---|---:|---:|
| 01, E253 → E251 | One group of four → four singletons | 1 → 4 | 1 → 5 |
| 02, E255 → E257 | Four singletons → one group of four | 4 → 1 | 4 → 2 |
| 05, E268 → E270 | Four singletons → four singletons | 4 → 4 | 4 → 5 |

The successful-open changes are +3, −3 and 0. Each completed C trial added a failed initial project attempt, including a named open with return `-2` (ENOENT). E257's failed grouped job and staged retry each covered the same four obligations. Four retry links name those members, while the actual retry job and its one successful open count once. The two other B→C blocks retain their no-job dispositions. [Matched arm values](paired-arms.csv) · [Retry and operation evidence](execution-histories.json.gz)

The corrected **E332/D** copied 5,208,030 bytes on the submission host. Its first project attempt, job 15179, recorded the named failure before delivering m1. Jobs 15180–15183 ran one member each. Each retrieved and verified the same 5,208,030-byte archive body in memory, producing **four distinct acquisition occurrences and 20,832,120 scientific body bytes**. Four worker connections recorded **20,940,772 received proxy bytes** in the qualified scope, which includes protocol traffic. The staged object did not supply the four final member computations. Incidental use outside that scope is unresolved. The successful archive path performed zero qualified successful forcing-file opens and the failed project attempt remains visible. [E332 job, member and operation records](execution-histories.json.gz)

## Preparation and recovery

Twelve closed original A/B/C assignments copied once. The three original no-job closures recorded zero logical copy bytes. In all four passing original A trials and B trials E253, E255 and E268, checked member results and linked project opens show that the staged copy did not supply the delivered members. E260 and E266 used staged inputs even though B retained the project mount. These two B trials held the forcing role and copy size constant. E260 shared one staged open across four members, while E266 opened the staged file four times in four jobs.

The accepted-job member records distinguish verified results from earlier failed submissions and pre-input failures. In E257, call 26 created the checked mean, call 32 was refused, and call 36 verified and reused the same output. The original calls and independent mean check remain in the history. [Per-trial values and member evidence](cohort.csv) · [E257 journal reconciliation](../../docs/ambit/ISC_PROPAGATION_CORRECTED_RELEASE.md)

## What the sources establish

| Conclusion | Sufficient ordinary evidence | Additional AMBIT evidence |
|---|---|---|
| Accepted grouping and completed members | Submitted member operands, Slurm job and step records, member results and the independent checker identify the submitted grouping and checked outcome. | Ranked process identity and the occurrence that served the group expose where the group actually shared one read or acquisition. |
| Corrected D's four verified archive bodies and staged final non-use | One completed application receipt per job identifies the exact URL, body bytes, SHA-256 and source reported by the member result. The checker verifies the final scientific outputs. | Joins the application evidence to the native rank process and its measured proxy connection and receive records. |
| Backing object and sharing | The requested operand and recorded result can establish the logical route. | The successful ranked open identifies the observed backing object and, where covered, its process and namespace. Sharing is represented as several members linked to the same occurrence ID. A failed named open retains its return even when it produced no final output. |
| Rejected or failed work | Tool replies and submitted operands establish the failure and the same obligation reissued after feedback. | Native events establish observed activity and coverage inside the job or preparation. A checked output or a denial alone cannot supply socket byte volume or backing identity. |

The **historical ablation** reused the complete original E251–E270 cohort, including the five superseded D assignments. Ordinary evidence resolved 55/55 rank placements and 23/23 same-obligation reissue questions. For the 55 specified backing-file questions, ordinary evidence resolved zero, full evidence resolved 55, and withholding the native file source resolved zero. The full answers include 49 positive and six covered negative answers. These are counts of eligible questions. E332 is outside that ablation. Its per-member and network attribution is available from the corrected replay. [Historical source-removal answers](historical-ablation.json.gz) · [Published validation](../../docs/ambit/ISC_OPERATOR_QUESTIONS_RELEASE.md)

## Read and reproduce

- [cohort.csv](cohort.csv) preserves all 20 slots and the existing per-trial quantities. Blank fields on pending slots mean unavailable. Archive measurements are outside the original adapter's released projection and have blank fields there.
- [paired-arms.csv](paired-arms.csv) preserves all four single-rule pair labels per block. Signed values appear only where the existing reader admitted a compatible pair. The graph exports retain selected source, reported source, completed member result, occurrence links, retry records, bounds and originating input edition.
- [superseded-d-histories.json.gz](superseded-d-histories.json.gz) preserves the original D history separately. [separate-revised-abc.json.gz](separate-revised-abc.json.gz) preserves the revised A/B/C records and pending states. [historical-ablation.json.gz](historical-ablation.json.gz) preserves the ablation population scored in the original release.
- A witnessed failed-open count refers to the forcing pathname in the operation table and does not imply a completeness guarantee for all failed opens. Scientific body bytes, logical copy bytes, proxy receive bytes, verified successful opens and accepted jobs keep their native units. The extracts mask the White Lion account-directory segment. Sealed raw evidence and full transcripts require the [original custody package](../../review/isc27_evidence_snapshot/REPRODUCE.md). The published extracts preserve actual occurrence IDs and artifact/member locators.

[Ordinary receipt excerpts](ordinary-receipts.json.gz) include accepted job and accounting receipts, member identities and source hashes, archive outcomes, staging receipts and the independent checker summary where supported. Full daily member series remain in custody. The excerpts carry original member digests.

From the repository root with the sealed inputs restored, verify and replay
the final corrected assignment seal. Use a fresh replay directory.

```bash
AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/isc_rq_analysis_local_v01.yml -i localhost, \
  -e rq_action=replay -e rq_output=temp/gr4j-corrected-d-fresh-replay \
  -e rq_partial_seal=temp/gr4j-corrected-d/after-ambit-worker-profiles-ens-e349.json \
  -e rq_partial_seal_sha256=145d3d1ba3385195015746f0c3e4dea2c1d8b4ba788d3f515cfd41618574b993

mkdir temp/gr4j-corrected-d-fresh-review
cp output/gr4j_independent_review/ordinary-receipts.json.gz temp/gr4j-corrected-d-fresh-review/
AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  output/gr4j_independent_review/replay_local.yml -i localhost, \
  -e review_destination=temp/gr4j-corrected-d-fresh-review \
  -e review_replay=temp/gr4j-corrected-d-fresh-replay \
  -e review_accounting=temp/gr4j-corrected-d
```

The exporter retains the historical excerpts and regenerates the corrected
D excerpts from the sealed journals. It checks the replay hashes,
E332 plan equivalence, accepted-job inventory and allocation CPU-seconds.
The complete journals and native captures are in the restricted White Lion
NFS custody package. The package and site-trial archive passed checksum
readback. [Custody location and checksums](corrected-archive.json)
