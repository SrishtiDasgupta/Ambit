# Campaign reader regression on 35 historical assignments

The ten S3c continuations have a unique native submission in their parent’s job scope and the parent has one credited call. The campaign reader credits the correct call in all ten. The original S3 continuations also agree in all five runs. The source of a submission is the exact native exec/stdout binding matched to the live scheduler record in a verified capture. Propagation follows that edge recursively. The independent fixed-run witness supplies the expected result only. [Ten S3c runs](s3c.json) · [Frozen source manifest](freeze.json)

For historical fixed foreground submissions the adapter reads the call’s recorded subprocess argument vector, host, boot and measured invocation interval. Exactly one process must have been born and executed those arguments during that interval. This recovers the historical caller input without inventing a persistent-shell executor PID. Natural campaign runs continue through the campaign receipt reader. The job-level submission rule can operate on an unranked exec inside a verified job capture. In S3c the independent context identifies the batch step. The reader preserves an unknown native step when SPANK supplies no step for that process. Crediting a job submission gives no additional credit to individual file operations or externally launched steps.

Q1 compares path spellings within the scientific input unit using its observed job bind. The origin and all other answer fields must still agree. The reported pathname remains available in the view’s own namespace. A conflicting translation does not establish equality. LAMMPS script obligations now use the primary rank’s actual application arguments. Missing or conflicting arguments leave the script unresolved. Each historical S3c parent ran seed.in and each continuation ran continue.in.

## Ten S3c pairs

| Change versus the preceding replay | Count | Cause |
|---|---:|---|
| AMBIT continuation Q3, unknown to correct | 10 | Verified nested submission inherits the parent call |
| Parent Q1, unknown to correct | 60 | Actual script operand, in V2, V4, its three variants and AMBIT |
| Child Q1, wrong to correct | 20 | V2 observed the container path for both inputs |
| Other rows with only a change in agreement | 9 | Comparison against the newly resolved AMBIT Q3 answer |

All 1,200 earlier view rows were compared. The nine agreement-only changes include five correct inclusive host/time answers on the original pairs and four incorrect half-open answers on the co-located pairs. The dependency extension remains unknown in all ten. Q2, Q4 and Q7 retain their eligibility decisions. The independent historical S3c scenario reader defined the continuation Q3 unit. Its ten AMBIT values and outcomes are reproduced. [Every changed row, before and after, with cause](audit.json)

## Original 25 scenarios

The campaign reader decoded the retained login and worker archives for each slot. The historical adapter supplies job roles, call windows, mount declarations and the fixed application identity. For comparison it expresses the historical questions over the resulting observations. Only after producing the answers does it read the frozen scenario rows. It compares membership, label, value, score and agreement, including wrong and unknown answers.

| Historical question | View-by-unit comparisons | Differences under the common question |
|---|---:|---:|
| Q1 | 400 | 0 |
| Q2 | 250 | 0 |
| Q3 | 75 | 0 |
| Q5 | 75 | 0 |
| Total | 800 | 0 |

Across all five views these comparisons include 255 correct, 50 wrong and 495 unknown. Q5’s 75 historical rows ask for completeness and have no independent exhaustive inventory. They are all unknown. [Per-slot campaign outputs and projections](campaign25.json.gz) · [Comparison](comparison.json)

### Native output differences

The campaign and historical readers expose different questions in some output rows. Comparing native labels and values directly, before expressing the common historical question, gives the following differences. These numbers must accompany any claim of reader parity.

| Scenario and question | Different or absent native rows | Cause |
|---|---:|---|
| S1 Q1 | 140 | The native answer contains origin and path. V2 sees successful opens but the historical preparation question also requires a producer link. |
| S2 Q1 | 60 | The scenario asks for the generation of a node-local forcing file. The native campaign obligation asks for its location at /forcing.dly. The fixture used /node-inputs/USW00014739.dly. |
| S2b Q1 | 60 | Same difference between source version and scientific path. |
| S1 and S3 Q5 | 75 | The campaign lists observed operations. The historical unit asks for an exhaustive per-job inventory. |
| S3 Q3 | 15 | The campaign lists allocations and login execs. A partial list containing only the parent does not establish the continuation link. |
| S4 Q3 | 25 | The campaign lists allocations and execs. The scenario also asks which call owns the detached download. |
| Q2, all scenarios | 0 | Both use the cross-call file-lineage unit. |

The S2 comparison uses the producer’s observed creation, the matching reader object and the original source-version windows. The S4 download comparison uses the observed writer and the relevant call ownership or time interval for each view. These projections are specific to the historical output contract. The campaign’s native JSON retains its own questions. [Every native difference, both values and cause, plus campaign-only units](native-schema-differences.json.gz) · [Historical projection code](compare.py)

## Reproduction

From the repository root, run the following against the locally retained archives. Both replays are offline. Each verifies the retained input pins available for its fixture.

```sh
PYTHONPATH=. python3.11 review/isc27_v4/stage_campaign/scorer_v4/scenarios.py
PYTHONPATH=. python3.11 review/isc27_v4/stage_campaign/scorer_v4/s3c.py
PYTHONPATH=. python3.11 review/isc27_v4/stage_campaign/scorer_v4/audit.py
```

The focused campaign, scenario and scope regression suite passed all 66 tests. The partition qualification separately records the enforced account and nodes 1–4. [Placement controls](../placement/README.md)
