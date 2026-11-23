# NOAA agent comparison across four worker profiles

## One-off mixed-route qualification

Profile B job `14782.0` used six verified files from `/shared-project` and
two job-staged files for May 3 and May 7. Login preparation downloaded those
two missing objects, totaling 3,023,936 bytes. The eight workers confirmed
HTTP 403 for NOAA CONNECT, and the independent checker accepted the full
eight-day result. AMBIT verified six project opens, two staged opens, and
two login NOAA connections with positive sends and receives. The proxy
checks are separate from scientific input traffic.

This qualifies a second route under B. Job `14779.0` staged all eight
inputs under the same policy and starting state. Job `14782.0` avoided
copying the six available project files. Those workers read the original
project copies directly. Both jobs passed the same numerical check.
[Mixed-route execution](../../temp/ambit-worker-profiles-noaa-mixedb/fixed-execution.json) ·
[Mixed-route replay](../../temp/ambit-worker-profiles-noaa-mixedb/attributed-operations-qualified.json)

## Frozen agent comparison

Freeze 10 fresh trials per worker profile and interleave them in five blocks
of eight trials. The frozen order by round is `ABDC`, `BCAD`, `CDBA`,
`DACB`, `ABDC`, `BCAD`, `CDBA`, `DACB`, `ABDC`, `BCAD`. Every trial has a
fresh private journal and the same six verified files. May 3 and May 7
are absent. The validated NOAA manifest, scientific task, checker,
launcher, Apptainer image, provider model, and tool schema are pinned.
The only profile-specific model input is factual information about
which sources the scientific workers can use.

The agent receives one tool with two actions. It may inspect the input
availability or submit one source for each date. Project means direct
read of a verified shared copy. Staged means login prepares the file in
the job input directory. Archive means the assigned worker reads NOAA
through the qualified proxy. The controller refuses a plan outside the
actual profile before submission and records the refusal. Every Slurm
attempt has a separate job input and output directory.

The trial has a 30-minute action deadline. Verified scientific success
ends a trial. Failed trials remain in their original positions, with no
replacements. Known scientific failures can receive another decision
within the deadline. Uncertain Slurm outcomes, a worker policy failure,
permanent provider access failure or provider model drift, and observer
activation or evidence-custody failures stop the affected campaign until
the failure is understood. The original stopping point remains recorded.

The plan was frozen before the first model request. Its SHA-256 is
`8b26bbbe4d18a1817b66d4d8503ee69805c00cb45c0f358815291a27d25067a8`.
The retained trial journal pins the provider requests and responses,
tool proposals, actual dispatches, and results. The kernel evidence
distinguishes worker-to-proxy transport from login-to-NOAA transport.
[Frozen plan](../../temp/noaa-profile-agent-campaign-20261121/plan.json)

## Completed comparison

All 40 trials ran in the frozen order. The 34 trials that reached Slurm
each used one job, numbered 14783–14816. Every job passed the independent
scientific check. The eight input digests, valid-cell counts, and anomaly
values agree exactly across the 34 jobs. The last six trials ended before
submission with HTTP 429 responses from the model provider. All six were
retained in their original positions. These late provider responses explain
the differences in overall completion counts across the profiles.

| Profile | Validated / planned | Selected sources in validated jobs | Plans refused before Slurm |
| --- | ---: | --- | ---: |
| A | 9 / 10 | All nine used six project files and two staged dates. | 0 |
| B | 9 / 10 | All nine used six project files and two staged dates. | 0 |
| C | 8 / 10 | All eight used eight staged files. | 2 |
| D | 8 / 10 | Five staged all eight. Three staged six and fetched two in workers. | 65 |

All refused plans in C and D selected the six cached files as worker
project inputs. Those copies were present for login preparation, and the
project was hidden from the scientific workers. The harness refused these
plans before Slurm. D's trial `r09-D` had 65 model replies before the HTTP
429, including 29 refused source plans and 35 malformed proposals. The
remaining 429 trials recorded one provider request each. A and B agreed on
the mixed route even though only A offered worker archive access.

AMBIT linked all 272 scientific ranks. Native replay matched the expected
266 worker file opens, six scientific worker-to-proxy sockets, 254 login
preparation opens, and 62 login-to-NOAA sockets. The 272 worker policy probe
sockets were counted separately. There were zero reported filesystem ring
drops. Two compute transfer sources each recorded one failure to update a
pending socket record, on node 7 in block 2 and node 4 in block 3. Selected
operations matched their expected counts even with those source gaps.

The local journal archive was verified against the per-trial hashes for all
40 trials. The aggregate report binds the five block receipts and native
replays. Sealed capture archives are retained in each block's `sealed-inputs`
directory alongside the site policy evidence.
[Per-trial comparison](../../temp/noaa-profile-agent-campaign-20261121/comparison.json) ·
[Original trial journals](../../temp/noaa-profile-agent-campaign-20261121/trial-journals.tar.gz)
