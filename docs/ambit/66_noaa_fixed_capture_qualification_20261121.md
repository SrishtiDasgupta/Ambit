# NOAA fixed capture qualification

21 November 2026 · White Lion · jobs 14755 and 14756

## Login transfer failure

The stopped capture for agent block 5 had the same manifest digest as the retained audit. Its sealed collector diagnostics preserve the rejected 352-byte record, SHA-256 `4b5b33ba5d8688e37934b4b0ffeda49aee134004ac2c529cb0afb39c812a3ea7`. The Python decoder independently rejected it with `Unix family requires Unix transport`. It was a UDP receive returning `EAGAIN` with an IPv4 local endpoint, an unnamed Unix remote endpoint and no transfer bytes. The archived accepted stream contains 5,222 decodable records. Its terminal reported 5,221 callbacks, 5,222 writes and one rejection. [Recovered native bytes and terminal](../../temp/ambit-oisst-policy-repeat-5-1120t231138z/network-replay-inputs-white-lion-login.json) · [Verified historical audit](../../temp/obs-audit-oisst-block5-recovery-white-lion-login.json)

The kernel producer stored peers under process ID and descriptor number. A process could close a Unix socket, reuse the descriptor for UDP, and carry over the Unix peer when the UDP receive had no peer of its own. In a private White Lion control, the old producer emitted the same invalid combination and the collector stopped with status 76. The corrected pair preserved the successful bind and the failed UDP receive. It recorded two callbacks, two writes, zero rejects, and no peer or bytes on the failed receive. The corrected producer binds cached peers to the socket cookie and network namespace observed at the socket hook. The collector counts each actual callback, including rejected callbacks, even if the enclosing libbpf poll returns an error. The C and Python ABI validation stays strict. The first native control was retained after its assertion overlooked the fixture's successful bind. The second control checked both operations. [Passed native control](../../temp/noaa-socket-control-20261121-002-white-lion-login.json) · [Focused regressions](../../tests/ambit/test_network_transfer_socket_identity.py)

The original recording remains incomplete. For jobs 14753 and 14754, the preserved application receipts and DNS-associated connections support four archive acquisitions. The capture lacks positive transfer observations for those sockets. Seven model calls in the full campaign also lack matching bidirectional transfer evidence. New calibration cannot reconstruct missing historical bytes. [Campaign evidence limit](64_noaa_oisst_staging_pilot.md#main-track-interleaved-agent-comparison)

## Filesystem reservation loss

On node 7, four private, four-producer controls each offered 100,000 opens with the same collector, object, and segmented recording path. The sequence was 4 MiB, 16 MiB, 16 MiB, 4 MiB. The kernel accounted for every offered operation. Each failed reservation corresponded to an event that never entered the ring. Collected records then reached the output without ABI rejections or userspace write failures.

| Ring capacity | Lost events in run order | Written records in run order |
| --- | --- | --- |
| 4 MiB | 37,132 and 26,864 | 62,868 and 73,136 |
| 16 MiB | 24,358 and 23,975 | 75,642 and 76,025 |

The larger ring reduced loss in both comparisons. The sustained burst still exceeded capture capacity. The ring size is an explicit setting pinned to the continuous observer release. Existing releases retain their prior settings. The qualification recorded 95,599, 97,026, 94,182, 95,445 and 98,628 filesystem events on login and nodes 4–7 respectively, with zero reservation failures on all five hosts. This supports the observed `openat` operations for the declared source scope. The counter does not measure all filesystem activity, read bytes or physical storage traffic. [Matched burst report](../../temp/obs-pressure-noaa-ring-20261121-001-white-lion-node7.json)

## Fixed NOAA results

Both jobs started from the same six verified cached inputs. May 3 and May 7 were missing. Both produced identical daily values, file digests and valid-cell counts in the independent eight-day check. Slurm completed both. The collectors were ready on login and nodes 4–7 before the controller ran. The six native sources on each host replayed cleanly and reported zero ring reservations lost, ABI rejections and userspace write failures. [Workload receipts](../../temp/ambit-oisst-policy-qualify-capture001/workload-reports.json) · [Pinned fixture and reference](../../temp/ambit-oisst-policy-qualify-capture001/sealed-inputs/fixture-receipts.json)

| Expected operation | 14755 direct, worker TCP allowed | 14756 staged, worker TCP restricted | Supporting records |
| --- | --- | --- | --- |
| Login cache verification opens | 6/6 | 14/14 | Journal read receipts and successful read-only opens in controller PID 173632, bounded separately to each trial |
| Login cache creation opens | 0/0 | 2/2, May 3 and 7 | Fetch receipts and successful create/write opens from the login controller |
| Login archive acquisitions | 0/0 | 2/2, May 3 and 7 | Verified fetch receipts plus same-process NOAA DNS, connect and positive TCP sends and receives |
| Worker archive acquisitions | 8/8, one per ranked worker | 0/0 | Per-rank input digests and byte receipts, authenticated rank entry, worker fork and successful exec, NOAA DNS, connect and positive send and receive on the same socket |
| Worker opens of staged inputs | 0/0 | 8/8, one per ranked worker | Per-rank date and input receipt plus authenticated rank entry, bounded worker lifetime, successful open and file object evidence |
| Scientific worker permission checks | 8/8 allowed and 8 separate numeric TCP probe connections | 8/8 reported `EPERM` for new IPv4 and IPv6 stream sockets and the NOAA probe, with zero inherited IP stream sockets | Policy receipts from the scientific workers. The observed allowed probe connections carried no correlated positive transfer. The denied checks were accounted for by receipts. |

| Rank | Date in May 2023 | Host | 14755 process fetching over HTTPS | 14756 process opening staged input |
| --- | --- | --- | --- | --- |
| 0 | 01 | node 4 | 591259 | 591307 |
| 1 | 02 | node 4 | 591258 | 591308 |
| 2 | 03 | node 5 | 567551 | 567580 |
| 3 | 04 | node 5 | 567552 | 567579 |
| 4 | 05 | node 6 | 567827 | 567855 |
| 5 | 06 | node 6 | 567828 | 567854 |
| 6 | 07 | node 7 | 566874 | 566902 |
| 7 | 08 | node 7 | 566875 | 566901 |

Socket transfers count successful positive send and receive observations joined by socket cookie, namespace and peer after connect. The application receipts establish the NOAA object and digest. Kernel transfer bytes at that boundary and verified NOAA payload bytes have different meanings.

## Reusable replay

The five local private transport archives contain the sealed filesystem, network, process and successful-exec streams, the SPANK journal and both manifests. Their total compressed size is 16,983,613 bytes. The offline reader checks each archive hash and then the individual file pins. It preserves the raw sensor ordinal in the canonical operation reference and includes separate source hashes for the process, successful-exec and notice evidence.

The targeted normalized replay agreed with the NOAA-specific native replay on **5/5 hosts**. The reusable host ancestry and process projection confirmed **34/34 actor windows**. These include 16 rank launchers, 16 scientific children and two trial windows of one login controller. SPANK supplies the job, step and rank anchor. The canonical binders independently linked **6,412/6,412 selected records** to the same processes and initiating tasks. This includes 30 file opens, 18 TCP connects including eight probes, 20 DNS resolution records, 30 positive sends and 6,314 positive receives. No selected operation or actor was unresolved in this qualification. The selected-operation interface retains sensor ordinals without representing a selection as a complete canonical stream. [Canonical attribution output](../../temp/ambit-oisst-policy-qualify-capture001/canonical-attribution.json) · [Private source archives](../../temp/ambit-oisst-policy-qualify-capture001/sealed-inputs/)

A separate whole-source check normalized all 480,880 filesystem records and all five DNS sources. Full connect and transfer normalization also passed on nodes 4, 5 and 6. On login and node 7, the full connect and transfer passes hit `relative Unix endpoint requires path context before canonical identity`. The per-record check preserved three affected observations on login and six on node 7 by raw source hash and ordinal. Canonical endpoint identity for a relative Unix pathname needs contemporaneous directory and mount context. This gap is outside the qualified NOAA TCP and filesystem claims. [Whole-source normalization check](../../temp/ambit-oisst-policy-qualify-capture001/full-source-normalization.json) · [Unresolved observations](../../temp/ambit-oisst-policy-qualify-capture001/unresolved-unix-endpoints.json)

Replay from the repository root with an unused output path.

```bash
umask 077
python3 -B -m src.ambit.noaa_oisst_qualification_replay \
  policy-qualify-capture001 \
  --output temp/ambit-oisst-policy-qualify-capture001/canonical-attribution-repeat.json
```

Both job claims apply to the fixed qualification. They leave the historical campaign gaps and the sustained-burst loss estimates intact.

The focused portable checks passed in two groups (176 passed and two skipped, then 29 passed). The separate loopback-enabled check passed all ten tests. The broader sandboxed suite surfaced additional failures, including denied socket binds and repository checks. The native White Lion fixture, both Slurm outcomes and the repeatable offline replay provide the platform evidence recorded here.

## Filesystem scope on the real four-node workflow

The second fixed pair, jobs **14757** and **14758**, used the same workload
bytes, pinned input manifest and independent numerical reference as 14755 and
14756. Each trial began with the same six verified files. May 3 and May 7 were
missing. The independent check agreed across all four jobs on the eight dates,
input digests, valid-cell counts and anomaly values. The direct workers passed
their TCP checks. The staged workers reported the expected three `EPERM` checks
and zero inherited IP stream sockets on all eight ranks.

Only the filesystem source used a narrower scope. Login captured a fresh,
operator-owned cgroup entered before the controller's unprivileged execution.
Nodes 4–7 used the existing `system.slice/slurmstepd.scope` parent, which
includes the Slurm worker groups created after the observers are armed. Native
process, successful-exec and network sources kept their original host scope.
SPANK retained the job, step and rank notices.

| Required NOAA filesystem evidence | Direct 14757 | Staged 14758 |
| --- | --- | --- |
| Login cache verification opens | 6/6 | 14/14 |
| Login opens creating the two missing inputs | 0 expected | 2/2 |
| Worker opens of assigned staged data | 0 expected | 8/8 |

The two trials archived **16,677 filesystem records** across the five hosts,
versus **480,880** in the retained root-scope pair. Both pairs used the same
16 MiB ring and had zero filesystem reservation failures, ABI rejects and
userspace write failures. These are record totals from separate capture windows.
The earlier matched pressure control established the effect of scope on
reservation failures under background load. This pair establishes coverage for
the declared NOAA operations in real Slurm jobs.

The first replay accepted the compute sources and rejected the login actor
because setup Python and `setpriv` ran on the same PID before the workload
exec. The corrected reader selects the successful exec in effect throughout
the receipt's process window, with exact arguments and unabbreviated lifetime
checks. The retained source records bind the workload exec to its new cgroup.
Using those same sealed bytes, native and canonical replay agreed on all five
hosts and confirmed **34 actor windows and 6,381 selected operations**, with no
unresolved selected rows. The first derived replay remains available.
[Acceptance and operation references](../../temp/ambit-oisst-policy-qualify-fs-scope001/filesystem-scope-acceptance.json) ·
[Workload receipts](../../temp/ambit-oisst-policy-qualify-fs-scope001/workload-reports.json) ·
[Sealed sources](../../temp/ambit-oisst-policy-qualify-fs-scope001/sealed-inputs/)

The scoped observers were stopped after the pair. The managed optional hook
remains selected for the tested release, as in earlier fixed qualifications.

Replay locally from the repository root with an unused destination.

```bash
umask 077
python3 -B -m src.ambit.noaa_oisst_qualification_replay \
  policy-qualify-fs-scope001 \
  --native-report native-join-scope-verified \
  --output temp/ambit-oisst-policy-qualify-fs-scope001/canonical-attribution-repeat.json
```
