# Unix sequenced-packet support for future campaign captures

## Prompt 1 — Integrate the existing collector and reader

Work in `/Users/di54nuv/CodeBase/Container_Vulner`. Make the existing Linux `AF_UNIX/SOCK_SEQPACKET` support available through the normal campaign launcher as an explicitly versioned observer release. The unit is a local Unix socket operation. Nine historical heat/LAMMPS host captures reported an unsupported socket type. Their collector recorded only a counter. The type and originating process of each historical rejection remain unknown.

1. Read `AGENTS.md`, the socket-type section of `docs/ambit/24_network_service_sensor_semantics.md`, the RF006 release and restoration receipts in `docs/ambit/79_hermes_revision_verification.md`, and the socket-type evidence in `docs/ambit/97_five_block_campaign_ledger.md`. Follow the path from a frozen campaign plan through launcher, staged host manifest, collector, packaged reader and offline analysis. Report the actual binary and BPF object digests selected for heat/LAMMPS and the corresponding candidate digests. Check what the other workflows select through their normal entry points.
2. Reuse the existing sequenced-packet collector pair and matching reader. Identify the smallest integration change needed. If a prospective plan can already select the complete release, demonstrate that path. Keep the selection on the trusted observer side and use the same observer configuration across A–D for a given workflow comparison. Preserve the task prompts, harness, worker policies, capture scopes and collection budgets.
3. For any missing wiring, write a failing regression first. Verify that the prospective launcher stages the intended artifacts and rejects an incompatible reader or object. Run the focused socket and launcher tests. Replay the sealed node 3 control using the packaged reader and check its result against the reference command below. The v0.3 fixture contains 26 sequenced-packet operations and two Unix stream operations. Six of the 26 lack sufficient context to identify a relative-path endpoint. Preserve those operations and their explicit identity limits.
4. Check how the candidate reports a genuinely unsupported socket type. Verify the bounded diagnostic for family, numeric type and process context, and the number of examples omitted. Preserve source-loss accounting and keep diagnostic examples outside verified operation totals. Maintain Unix IPC as its own transport in downstream analysis, separate from Internet access.
5. Return the changed paths, tests, prospective release and reader digests, the launcher's resolved configuration, and the remaining native qualification step. Preserve the sealed historical packages and assignment IDs.

From the repository root, the reference replay is

```sh
PYTHONPATH=. python3.11 -B tests/ambit/white_lion_socket_type_control.py replay temp/socket-type-control-seqpacket-v03-20261123-001.json
```

## Prompt 2 — Qualify the release on White Lion

Use the release and reader digests established in Prompt 1. Qualify this release for future measurements through the normal launcher. Use fresh off-paper IDs and the repository's White Lion Ansible wrapper. Keep the controlled socket traffic in an operator calibration outside the scientific jobs and measured agent windows.

1. Record the actual predecessor release and active session on every participating host. Use the existing activation and restoration procedure. Verify that each host selects the expected collector, BPF object and reader under the same capture settings as its comparison baseline.
2. Reuse the existing known-process controls for Unix stream and sequenced-packet sockets. Exercise the campaign-format capture on the login host and participating workers where support is claimed. Check sends and receives, zero-byte messages, a failed nonblocking receive, and the available endpoint evidence against the witness. A quiet scientific run with zero rejections cannot by itself qualify the socket type.
3. Exercise the affected heat and LAMMPS launcher paths with fixed off-paper controls. Keep calibration traffic separately identified. Check the scientific verdicts, rank/file attribution, sensor health, delivery and archive closure through the regular pipeline. Verify that prospective launcher previews select the qualified release consistently across A–D. Reuse existing platform receipts wherever the host, release and tested condition match.
4. Restore and verify each host's recorded predecessor. Rebuild the new qualification outputs from sealed evidence into a fresh directory. Record exact operation counts, unresolved endpoint identities, remaining losses, build digests and restoration receipts in the readiness ledger and paper brief. State which future claims the evidence supports. Treat adoption as a version change for prospective collection and keep the original five-block results as their own series.

## Implementation and White Lion receipts — 25 November 2026

The common launcher accepts the explicit `ambit.campaign-observer-release/v1` binding. It verifies the staged candidate bytes and predecessor receipts before activation, authenticates the installed release on each host, and restores each stopped observer's predecessor through its original root-owned session driver. The study preview exposes these pins and the study seal retains the restoration and stage receipts. The eight heat and LAMMPS previews selected the same release across A–D with zero provider calls and zero submissions. The work uses the already-staged RF006 build. The 352-byte ABI, 4 MiB network ring, filesystem cgroups, sensor scope, and storage budgets match the campaign baseline. [Heat previews](../../temp/seqpacket-heat-preview-001.json) · [LAMMPS previews](../../temp/seqpacket-trajectory-preview-001.json)

| Artifact | Five-block heat and LAMMPS SHA-256 | Candidate SHA-256 |
|---|---|---|
| Connect/shutdown collector | `3773beb5a5183a06a195f389b5fbf4990b99296d7dbc3e85cfff423c63cee471` | `da21d261ead2aa68a529a68ce5f5c6bdf2917ac1e0b200ad4162a60f2f7f68fd` |
| Connect/shutdown BPF object | `b37f3ef4075ccbc3fb23d71f0c9850802afe0f6ffe38e693321c1733a04dd186` | `0cb41114871ea63148ff9f94bf679ffedb737bc93881392a4dd2addae8f32788` |
| Lifecycle/transfer collector | `5cb25023e927e92a8381ce144f1947b389565b4ed8a5747eb60080da59c5f32d` | `209f9abee5c1fb332cbf162ef82ebc9efc3bd46095b6eff75a991842c00cb9c5` |
| Lifecycle/transfer BPF object | `e901cdd5a2b81de5c921ed008f33959ca7bc6c40d28dba015d44c516e5e80cb7` | `59e459b8d3ceac1ce080bb9a2a0d49f91f8e83679383ab06e322f52104fb1a9d` |
| Packaged reader | `86f9e42fdb8ac1d552ab231f99673773ab6a204b65dfcf6d487a3c0acd0a6759` | `8e8030c323f08ee271bd02da43d35d6f151669419732f1d926bfefd41f0e9d81` |

The historical stage is `obs-stage-20261121-worker-profiles-001`. The preserved NOAA paper bundles and pending GR4J plans also select this stage. GR4J uses only login and node 4. NOAA RF006 separately selected the candidate stage `obs-stage-20261123-noaa-b-001` for its fixed B qualification. The five live hook checks matched historical release manifests and the last recorded LAMMPS activation, T270, before qualification. [Preflight](../../temp/seqpacket-campaign-site-preflight-001.log) · [NOAA RF006](79_hermes_revision_verification.md#fixed-b-qualification-rf006-on-23-november-2026)

Campaign-format socket calibration T990 exercised the login host and nodes 4–7 outside Slurm and the measured agent windows. On **each host** the packaged reader recovered 26 Unix sequenced-packet and two Unix stream operations. The witnesses include one-byte and zero-byte sends and receives, a nonblocking receive returning `EAGAIN`, and connection and shutdown observations. All ten connect/transfer sources closed cleanly. Each host retained six relative-path operations without a canonical endpoint identity, for 30 across the five hosts. The raw counts include these observed operations. All five predecessor hooks were restored and both ownership paths were clear. The launcher had a Mac Bash empty-array error after the calibration work, so the stopped captures were materialized and exported with the existing archive plays. The empty-array iteration now works under Bash 3.2. [Pinned witness and source ordinals](../../temp/seqpacket-campaign-calibration-replay-001.json) · [Native archive receipts](../../temp/ambit-worker-profiles-traj-t990/sealed-inputs) · [Restoration](../../temp/ambit-worker-profiles-traj-t990/observer-restore.log)

A separate node 3 control used the candidate transfer collector to observe 80 nonblocking receives on an unsupported IPv4 raw socket bound to loopback. It transmitted no packets. The collector reported family 2, numeric type 3, protocol 1, the known PID and TID, cgroup, operation and boot-time interval. It recorded 64 diagnostic examples and 16 omitted examples. The source reported loss and wrote zero verified operation records. The result preserves the distinction between source-loss diagnostics and local Unix IPC counts. The nine historical rejected socket types and their processes remain unknown. [Negative control](../../temp/socket-type-control-seqpacket-candidate-unsupported-001.json)

The fixed PETSc heat control SH990 passed the independent 129-point field check as Slurm job 15042. AMBIT verified all eight seed opens by solver rank and the direct project route. The login transfer collector recorded one unsupported IPv6 raw socket observation, identified as family 10, type 3 and protocol 58 in the new diagnostic. Its source remains incomplete. The independent scientific check and the selected file, process and successful-exec sources support the ranked seed-open result. The offline fixed-control reader now admits the pinned subset of existing heat controls and checks the relevant closed sources. Two fresh replays reproduced the result byte for byte. [Heat replay](../../temp/seqpacket-campaign-heat-rebuilt-004/qualification.json) · [Native login audit](../../temp/obs-audit-worker-profiles-heat-sh990-white-lion-login.json) · [Restoration](../../temp/ambit-worker-profiles-heat-sh990/observer-restore.log)

The first fixed trajectory attempt T989 retained both pre-submission refusals. The frozen package contained the older validator that required all five cases. It submitted zero jobs and restored the original hooks. T988 carries the validator that admits the pinned two-case selection under the versioned observer qualification. The control commands and scientific inputs are the same. [T989 refusal](../../temp/ambit-worker-profiles-traj-t989/a-inline-execution.json) · [T989 restoration](../../temp/ambit-worker-profiles-traj-t989/observer-restore.log) · [T988 plan](../../temp/lammp-working-cleanup-20261125/references/ambit-worker-profiles-traj-t988/plan.json)

T988 passed the independent LAMMPS checker for both routes. In-run job 15043 passed with eight ranks covered and zero successful trajectory opens. In the deferred route, job 15044 wrote the 58,729-byte trajectory and job 15045 analyzed it. AMBIT traced the file write and read to rank 0 on node 4, with all eight ranks covered in each job. The in-run exact named-attempt total remains unknown. The node 6 transfer collector recorded one unsupported IPv6 raw socket operation and retains incomplete network coverage. All five hosts restored the prior hook. The detached analysis matched the independent recount, and a fresh evidence root with the same relative output paths reproduced all 11 output files byte for byte. [Independent and detached checks](../../temp/seqpacket-campaign-trajectory-rebuilt-001/admission.json) · [Rank and native source detail](../../temp/seqpacket-campaign-trajectory-rebuilt-001/qualification.json) · [Restoration](../../temp/lammp-working-cleanup-20261125/references/ambit-worker-profiles-traj-t988/observer-restore.log) · [Byte comparison](../../temp/seqpacket-campaign-trajectory-reproduction-001.json)

The native qualification supports the tested Unix operations and the stated heat and trajectory claims on the five hosts. Adoption requires a new prospective series with this release pinned across A–D. The preserved five-block assignments retain their original collector and coverage. GR4J remains on its frozen observer version. The focused socket and launcher suite passed 106 tests, and the additional heat and trajectory regression selection passed 56. [Focused tests](../../temp/seqpacket-campaign-focused-004.log) · [Replay tests](../../temp/seqpacket-campaign-replay-regression-001.log)

For the node 3 reference and the packaged-reader campaign recount, run from the repository root with a fresh output path.

```sh
PYTHONPATH=. python3.11 -B tests/ambit/white_lion_socket_type_control.py replay \
  temp/socket-type-control-seqpacket-v03-20261123-001.json
python3.11 -I -B -c 'import runpy,sys; sys.path.insert(0,sys.argv.pop(1)); del sys.argv[0]; runpy.run_path(sys.argv[0],run_name="__main__")' \
  temp/ambit-noaa-socket-seqpacket-20261123-001.pyz \
  tests/ambit/white_lion_socket_type_control.py replay \
  temp/socket-type-control-seqpacket-v03-20261123-001.json
python3.11 -B -m scripts.prepare_campaign_socket_replay_v01 \
  temp/ambit-worker-profiles-traj-t990 temp/seqpacket-campaign-calibration-replay-002.json \
  --reader temp/ambit-noaa-socket-seqpacket-20261123-001.pyz
python3.11 -B -m src.ambit.seeded_heat_replay \
  temp/ambit-worker-profiles-heat-sh990 --output temp/seqpacket-heat-review
python3.11 -B -m src.ambit.trajectory_publication \
  temp/ambit-worker-profiles-traj-t988 --output temp/seqpacket-trajectory-review
```
