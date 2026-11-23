# Network-Service Sensor Semantics

## Unix sequenced-packet controls and the NOAA B gap — 2026-11-23

The candidate adds `AF_UNIX/SOCK_SEQPACKET` to the two subtree collectors used by the study. Its distinct transport label, `unix-seqpacket`, identifies ordered local messages. It keeps Unix IPC separate from off-node archive traffic. Socket creation itself is outside the operation counts. On White Lion node3 a known process exercised unnamed pairs, abstract addresses and relative filesystem paths. The two collectors covered bind, listen, accept, connect, send, receive and connected shutdown. The controls included one-byte and zero-byte messages and a receive that returned `EAGAIN`. Ordinary Unix stream pairs supplied the comparison. [Pinned build](../../temp/network-shutdown-build-seqpacket-20261123-002.json) · [Eight controls and original wire records](../../temp/socket-type-control-seqpacket-20261123-003.json)

The reader recovered all 26 sequenced-packet records and both stream records, including the correct process, cgroup, time interval, peer form, return value and transport. The canonical normalizer identified the endpoint on 23 of the 26 sequenced-packet records, including every send and receive. Three relative-path operations lacked the directory and socket-object evidence required for a stable endpoint identity. These were the server bind and listen and the client shutdown. Their raw operations remain available. A sequenced-packet receive without any observable peer remains an explicit source loss. A subsequent report must keep those endpoint identities unknown. [Reader and independent checks](../../tests/ambit/white_lion_socket_type_control.py) · [Replay summary](../../temp/socket-type-replay-seqpacket-20261123-003.json)

The retained NOAA release on login and node5 used the 352-byte ABI with pathname context disabled. A second candidate built with that setting and the same 4 MiB ring also recovered all 26 sequenced-packet records and both stream controls in eight cells on node3. Twenty of the 26 sequenced-packet operations yielded a canonical endpoint identity. The additional three unresolved identities were the relative-path connect and two sends. Individual raw operation counts remain distinct from counts by identified endpoint. [NOAA-format build](../../temp/network-shutdown-build-seqpacket-v03-20261123-001.json) · [Native records](../../temp/socket-type-control-seqpacket-v03-20261123-001.json) · [Replay summary](../../temp/socket-type-replay-seqpacket-v03-20261123-001.json)

The prospective reader was built twice from the pinned NOAA v0.3 study runtime, replacing the socket codec and endpoint schema. Both builds produced SHA-256 `8e8030c323f08ee271bd02da43d35d6f151669419732f1d926bfefd41f0e9d81`. Isolated replay using the packaged modules reproduced both site control receipts. Before RF006 activated the 352-byte candidate, the assignment verified that each staged manifest retained the previous filesystem capture cgroup and other observer settings. [Reader build recipe](../../scripts/prepare_noaa_socket_reader_v01.py) · [Pinned reader](../../temp/ambit-noaa-socket-seqpacket-20261123-001.pyz) · [Previous node5 release](../../temp/obs-stage-20261121-worker-profiles-001-white-lion-node5.json)

RF006 exercised the 352-byte instrument on the login kernel and on nodes 4–7. All ten connect/transfer terminals closed cleanly. The strict B receipt binds the scientific and probe intervals to the eight worker ranks. [White Lion job 14886 and per-host terminals](79_hermes_revision_verification.md#fixed-b-qualification-rf006-on-23-november-2026)

When a known family uses another unsupported type, an incomplete capture reports the numeric family, type, kernel protocol, operation, thread and process IDs, cgroup and entry time. The diagnostic retains at most 64 examples per collector session and reports the number without examples. It never contributes an operation to the scientific totals. An isolated pre-extension control generated 80 rejected calls, identified 64 individually and reported 16 without an example. [Diagnostic control](../../temp/socket-type-control-socktype-20261123-002.json)

For these workflows, the existing IPv4/IPv6 TCP and UDP, Unix stream and datagram, and Netlink raw and datagram paths remain the starting set. NOAA and the proposed shared-input ensemble need resolver and archive attribution when a route fetches. Heat and trajectory analysis need the actual MPI runtime identified before making communication claims. A socket trace alone cannot quantify data exchanged through shared memory or RDMA. Extend coverage again when a fresh diagnostic links another type to a declared measurement. Historical B retains six of eight ranks for joint coverage and an unidentified rejection. [Historical B diagnosis](79_hermes_revision_verification.md#why-fixed-b-has-six-ranks-with-joint-network-coverage) · [Native control playbook](../../deploy/ansible/network_unsupported_type_control_v01.yml)

To replay the checked site controls from the repository root, run

```sh
PYTHONPATH=. python -B tests/ambit/white_lion_socket_type_control.py replay temp/socket-type-control-seqpacket-20261123-003.json
```

## Relative Unix stream peer evidence — 2026-11-21

The opt-in `unix_socket_path_context` profile preserves the relative name passed
to `connect`. At the kernel hook where the Unix stream implementation has selected
the peer, it also records the caller's mount namespace, its lookup directory,
and the selected socket file. The directory and socket file each carry mount ID,
device and inode. The directory evidence is withheld if the kernel's sequence
for shared working-directory or root changes differs across the lookup window.
The peer file's mount comes from the selected kernel socket's bound path. It can
differ from the mount for the caller's working directory or the lookup spelling.

The connect and transfer producers observe the same connection independently.
The transfer producer carries that context into connected sends and receives
through a bounded cache keyed by the verified socket cookie and network namespace.
A later `chdir` or `EISCONN` cannot assign the activity to another socket with the
same relative name. Normalization preserves the raw name, file evidence and source
reference. It identifies the peer by host boot, observed mount namespace and
socket file mount/device/inode. The lookup timestamp can differ by a few
microseconds between the two producers. A successful connection and a send retain
their own outcomes. Only a successful transfer reports transferred bytes.

The White Lion login control `ambit-unix-path-20261121-004` matched both
connections, both sends after `chdir` and both subsequent `EPIPE` sends to their
original peers. The two successful sends moved 4 and 5 bytes. Each client also
produced one failed missing-path connect and one failed reconnect, with no
resolved peer attached to either failed connect. Both collectors reported zero
ring reservations lost and zero ABI rejects. Local replay reproduced the result
from the byte-pinned raw sources. The fixture uses one mount namespace and two
directories, including a symlink alias, and submits zero Slurm jobs.

The witness requires a successful relative Unix stream connect observed by the
armed producer, a stable lookup directory and a retained cache entry for transfer.
Relative datagram destinations, inherited connections established before capture,
and legacy records with only the spelling can still leave the peer unresolved.
The historical NOAA records retain that gap.

## Connected peer cache and callback accounting — 2026-11-21

Only the live socket cookie and network namespace can select a cached peer.
The socket hooks first attempt to read the connected peer from the kernel.
For a failed receive, the returned peer address buffer supplies no evidence.
A failed peerless receive can retain its socket identity and error with an
absent peer and absent transfer bytes. The collector counts each callback
before validation and keeps rejections visible in the terminal. A connection
still requires separate positive send or receive evidence to support a
transfer claim. [Observed defect and control](66_noaa_fixed_capture_qualification_20261121.md#login-transfer-failure)

## Shutdown peer diagnostics — 2026-11-20

The native collector's bounded peer diagnostic map now groups dropped
shutdown observations by socket family, kernel state, errno, presence of an
IP destination port, and whether peer absence was verified. It samples the
socket at the security hook and the outcome at syscall exit. The terminal
diagnostic reports aggregate counts and retains the source-loss gate and wire
format. In four-node White Lion job `14725`, the diagnostic captured one
IPv4 `TCP_LISTEN` socket per node with zero destination port and a successful
shutdown. [NOAA controller replay](64_noaa_oisst_staging_pilot.md#first-matched-result--2026-11-20)

The isolated build uses `network_shutdown_diagnostic_build_v01.yml`. The
combined `network_shutdown_srun_control_v01.yml` builds the subtree variant,
starts only the socket diagnostic on nodes 4–7, and runs eight `/usr/bin/true`
workers in one four-node step after every recorder is ready. It leaves the
installed AMBIT release and previous archives in place. Use one fresh build
ID and keep all five Mac receipts even if a diagnostic records loss.

The corrected producer admits a dedicated listener shutdown subtype only for
a successful call on a kernel-observed IP TCP listener, with a bound local
port and no peer. It keeps socket identity and local binding. Ordinary
connected shutdowns and failed peerless calls retain their existing record
types. Other unresolved peers remain source loss. In job `14726` the
corrected collector retained one local listener shutdown per node, each
with kernel process name `slurmstepd`, and all four collectors reported zero
pending, drop, decode, or write losses. The test exercised the shutdown
producer only. Promoting the change to the shared observer release requires
the matching reader and producer pair.

## Unmatched exit accounting — 2026-11-20

In the NOAA observed pair, all four compute hosts reported two more native
connection exits than submitted connection records and zero ring loss. The
native terminal reports identified two pending misses on each host. The prior
health schema did not express this distinction and rejected the combined
network replay, including its independently recorded DNS and transfer sources.

The socket finalizer now accepts a failed terminal with that exact,
independently reported discrepancy and exposes it as `unmatched_socket_exits`.
The source remains incomplete and the unmatched exits have no event or actor
identity. Accounting discrepancies outside this case remain rejected. Native
collector binaries and archive bytes are separate inputs to the repair.

## Datagram connect validator correction — 2026-11-16

The paired diagnostic captured a DNS-related UDP connect record, protocol 17,
operation 3, with a remote IPv4 port 53 and absent local endpoint. The native
validator rejected it because it restricted connect to stream transports, even
though the producer and Python ABI support peer selection for datagram sockets.
The native validator now permits connect across its already enumerated transports.
Connect does not establish a stream handshake or successful application exchange.
An absent local endpoint remains absent; no local address is inferred.

The ABI is unchanged. Identity, interval, endpoint, padding and errno checks remain
in effect. Added regressions compile and exercise the actual C validator against
successful/failed UDP connects and corrupt peer/padding/identity cases, plus Python
codec round-trip. These tests await user execution; rebuilt native collectors and
real DNS activity must pass before this change is platform-qualified. No ring
overflow was reported for the rejected record; the ABI rejection remains explicit
in the old raw evidence.

## Controller collector death qualification

The generic controller fault campaign v0.5 independently kills each of the three
native network producers through a verified pidfd while its worker is held at
the first proposal. The expected result is launch failure, worker and producer
termination, an empty workload scope, a surviving receiver and retained abort
evidence. It is not a clean network capture. A missing terminal after SIGKILL
remains missing; no loss-free terminal or event count is inferred. Context,
configuration, process lifetime and failure evidence are independently replayed
before the campaign is sealed. Native ABIs/collectors are unchanged. The nine-cell
White Lion campaign `controller-capture-qualification-20261111-ne-002` passed
with independent semantic replay, manifest
`6f8800513fa7d7edf073f2824204cd4d912473544ffdecfd7a531c1fdc1c5baa`.
All three independent producer deaths met the stated containment checks. This
qualifies those frozen fault cells, not clean network evidence from killed
collectors or complete workflow G.

## Local wildcard bindings

IPv4 `0.0.0.0` and IPv6 `::` are valid observed local wildcard bindings, including
UDP autobind. Retain them literally; do not substitute a routed interface address
or interpret them as a concrete peer. Native v0.3 local endpoint validation admits
these values while remote peer validation continues to reject unspecified IPs.
Port, length, padding and transport checks remain strict. The 2026-11-11 revision
has compiled validator regression coverage but still needs live qualification.

## Asynchronous connect and accepted local endpoints

The engineering controller probe uses timeout-enabled sockets: Linux connect may
return EINPROGRESS while the language runtime waits for completion. Qualification
must preserve that syscall outcome. It accepts this attempt only when a later
successful nonempty send has the same socket cookie, namespace and remote endpoint,
with the expected actor and execution interval. Other nonzero outcomes still fail.
This corroborates later socket usability, not a successful return from connect.
The successful accept and remaining TCP operation coverage are separately required.

Kernel capture reads local IPv4/IPv6 addresses and ports for bound sockets,
including sockets created by accept. It does not infer a local service address from
the remote peer. An unbound port at pre-connect time remains absent; helper read
failure remains incomplete evidence. Fresh native and combined qualification are
required for this producer revision.

## Peer identity during TCP teardown

The shared kernel peer reader accepts IPv4/IPv6 TCP tuples in ESTABLISHED,
FIN_WAIT1, FIN_WAIT2, CLOSE_WAIT, LAST_ACK and CLOSING. Identity persists through
these transitions; this does not imply syscall success. UDP still requires
connected state. Listening, handshake, CLOSED, TIME_WAIT and unsupported
protocols are rejected. Endpoints come from the observed kernel socket.
Failed lookup still records incompleteness. This 2026-11-11 revision requires
fresh live qualification; old incomplete evidence must not be rewritten.

The combined controller nominal qualifier now exercises all seven TCP socket
operations and an exact UDP DNS query/answer under the same controller subtree.
`controller_qualification_network_probes` compares original decoded evidence with
the frozen engineering probe and verified controller lifetime/phase binding.
Query attempts remain distinct from responses. Missing operations, wrong actors,
changed endpoints, late responses or source loss fail qualification regardless of
worker exit. Live combined execution is pending; this is no new platform receipt.

## Combined native lifecycle — local implementation, 2026-11-11

`network_dynamic_runtime` owns DNS and both socket producers as one capture.
The Linux backend starts only digest-pinned installed artifacts, observes their
root process identity and waits for native readiness. The caller must keep its
workload blocked until `require_ready_before` accepts its enrollment timestamp,
monitor `require_live`, and abort the owned session on caller failure. Collector
readiness alone does not prove workload enrollment or complete lifetime coverage.

Finalization checks subtree population and identity, sends stop to every producer
before reaping any, and preserves independent loss counters. Shutdown failure
retains an unpublished failure prefix. Clean shutdown with detected native loss
can publish a replayable incomplete package, explicitly marked unclean. Replay
uses the original three native decoders and configuration/artifact pins; it does
not replace dynamic DNS accounting with the older aggregate terminal format.
No application paths, workload names or fixed descendant IDs control matching.
Controller launch v0.5 now wires this lifecycle through `controller_network_capture`,
including enrollment/host/boot/phase binding and independent CLI replay. Combined
platform qualification is still pending; individual collector receipts do not
qualify the integrated lifecycle.

## Socket subtree candidate — 2026-11-11

**Membership receipt:** `network-socket-subtree-qualification-20261111-001`
passed on White Lion login, including independent semantic replay. Package:
`/var/lib/ambit/qualification-evidence/network-socket-subtree-qualification-20261111-001`.
Manifest: `484b33d82b46dde9a07c8affbaa15a53f3bfbbb7dd27fdad9bb288e4b5496aec`.
Runtime: `349bd824d6ccdc5cd139445ca3c0ea25346ce5b9879e32dfcac143e76794adad`.
Runtime provenance: `ab48df651b79399888ded0105725555aede9ba8b37ba67caa97d16688fd64ebb`.
The native build pins below apply unchanged. Both streams were clean: 15
transfer/lifecycle events and 6 connect/shutdown events across root, existing
child and nested child created after readiness; sibling events were excluded.
The local saved log confirms 19 tasks passed and replay equality. This qualifies
these membership probes, not loss/interruption or integrated workflow capture.
The implementation-pending descriptions below record the preceding state.

Native preparation `network-socket-subtree-20261111-controller-network-002`
completed. Transfer collector/BPF hashes are
`c75fbb3fb2d5239d4fdde3812f15e8029fdbcc81709b69d00a2bcabbbb13a70f` /
`4c888024b3a363242ce40d02c2b4bc4ac8a8430981e26f18fe00a7e0a7facedc`;
shutdown collector/BPF hashes are
`f231c73b93b86fde7ec988c88d64b64a0d06bfb213ea8948b3886773d8293131` /
`4d2174feb35a1cfdb021829e07e44779eb4404a8a313809cc5c6755d10de9fb7`.
Provenance: `0786edf761e5af31d69c3ab5ebe42811e19e95ea23279ebfd7113c1f7f04bb84`.
Sources: `09125b24a58bc7e420046c87d219baaca2933c1fc996caff5268a27ee381afd7`.
Compilation is not qualification.

`network_socket_subtree_qualification` and its same-named v01 administrative
playbook now provide root, existing-child, late-nested-child and outside-sibling
TCP probes. The late nested cgroup is created after both collector readiness
tokens. Each dropped worker is independently observed while blocked, released,
bounded and reaped; required operation sets are checked against its retained
identity, cgroup and BOOTTIME interval. Both producer terminals must be clean,
each included group must have required operations, and sibling events are
rejected. Replay re-reads immutable sources and reconstructs the results without
running workers. This new runner is locally implemented, not platform-qualified;
its report explicitly excludes loss/interruption and complete workflow claims.

The first subtree build exposed strict-warning failures in shared endpoint
helpers and tracing wrappers. Unsigned loop indices, signed capacity comparisons
after negative-result rejection, and explicit unused-context handling correct
these without changing ABI, capture scope or endpoint semantics. Native build
and platform qualification remain pending.

Inspection before controller integration found that production socket collectors
admit exact cgroup IDs, while the older scope qualification mode admits only two
frozen IDs. That mode is not arbitrary subtree coverage. A separately built
`AMBIT_NETOP3_SUBTREE` variant now uses a one-entry cgroup array and the kernel
`bpf_current_task_under_cgroup` helper. Configuration scope value 2 selects this
behavior; value 1 retains its existing frozen-set meaning only in its own build.
The builds are mutually exclusive. The new collector opens a no-follow cgroup
directory, checks cgroup-v2 filesystem and inode identity against the declared
target, installs its descriptor before attachment/readiness, and closes it during
cleanup. Missing membership or helper errors do not admit a task.

Both transfer and connect/shutdown objects reuse the existing event hooks, ABI,
loss counters and 4 MiB ring. The source-bound builder
`scripts/prepare_network_socket_subtree_v01.sh` compiles both artifacts twice and
requires byte-identical results. This is a new, unqualified native artifact set.
Root, old/new nested descendants, excluded siblings, loss and interruption must
be tested on-platform before complete controller network coverage is claimed.

## Dynamic DNS qualification receipt — 2026-11-11

Qualification `network-dns-dynamic-qualification-20261111-004` on White Lion login
passed the five declared engineering cells and independent semantic replay.
Root-private package: `/var/lib/ambit/qualification-evidence/network-dns-dynamic-qualification-20261111-004`.
Manifest SHA256: `44c9391342d3289eb8247f2071ab8389e9ca4667b291a31024406d077108ed60`.
Runtime: `531396e7df5205214e5d98ff2cfd859a94176ab88505e244f10621c75731f245`.
Collector: `26c5bebc0ec44649f61850a8266c61d9a134bb4304ea1e1485f37591ff09c4bd`.
BPF: `2a63f758732f839c3db786e8e33e27afa51b6fb7e1d1fae53bb61f59b40d3a9e`.
Native provenance: `c9d31f137234d977b8e2740b510f8d8776b3b5afb5309f0108ba872c1257f0dc`.
Native source manifest: `071e5ade13076a5cd40bbf91b5c6091926b852171680a4df04ecfb189b010584`.

Ordinary dynamic callers: five callers, four completed resolutions, one denied
send, nine native records, zero loss/pending failures. Duplicate-key conflict,
wrong peer and unanswered query each remained incomplete without a resolution
outcome. Paused-reader loss: 5,000 queries and responses, 3,518 retained records,
6,482 ring reservation failures, incomplete source quality. Every worker exited
zero; expected fault detection, not clean capture, is the fault-cell success
criterion. The saved local qualification log records separate replay and equal
reconstructed results. No complete-workflow or scientific measurement claim is
made. Earlier candidate/pending entries below describe preceding attempts;
controller-network integration remains outstanding.

[Previous: Pilot RC1 repeat acceptance](23_pilot_rc1_repeat_acceptance.md) ·
[Documentation index](README.md) ·
[Readiness authority](18_production_readiness.md)

## Dynamic DNS caller correction candidate — 2026-11-10

Qualification `20261111-003` reached a packet-query verifier rejection on helper
length bounds. Query and response packet copies now both preserve explicit
12..512-byte helper bounds with full-width unsigned lengths and compiler
barriers. This changes no event semantics, accepted topology or ABI; platform
loading and qualification remain pending.

Qualification `20261111-002` exposed a second verifier proof failure on the
accumulated destination offset. Its direct `<512` check is now preserved with
a compiler barrier as well as the length check. The payload limit, iterator
coverage, ABI and fail-closed behavior remain unchanged; loading is unqualified.

The first native qualification (`20261111-001`) was rejected by the kernel
verifier before readiness. Query iterator copying now keeps offsets and helper
lengths unsigned at full register width, with an explicit compiler barrier and
subtraction-based remaining-capacity check. This preserves the four-vector,
512-byte capture boundary and existing failure accounting; it does not change
the wire ABI or admit new topology. Fresh platform qualification remains pending.

Build correction (2026-11-11): all six tracing wrappers explicitly discard
libbpf's unused implicit `ctx` parameter under `-Werror`. Arguments, event
semantics and ABI are unchanged; native compilation and qualification must still
pass.

The original DNS calibration producer copies a single preregistered subject into
its packet records. It is not a dynamic controller DNS collector. The new
`network_dns_dynamic_v02.bpf.c` / `network_dns_dynamic_collector_v02.c` candidate
removes PID/TGID/UID/GID/comm from configuration. It extends the existing network
sensor family; it does not inherit the original producer's qualification.
The native candidate, portable decoder and source-bound engineering runner are
implemented; compilation on White Lion and real-platform qualification remain
pending. It is not yet installed in the controller launch path or admitted for G.

The caller witness comes from the actual socket-send call: task/process birth
BOOTTIME, PID/TGID, credentials, comm, current cgroup, socket network namespace and
kernel socket cookie. The shared send engine observes `sock_sendmsg`,
`inet_sendmsg` and `inet6_sendmsg`, with an owning-hook record to avoid counting
nested calls twice. The INET hooks also cover batched sends that bypass the outer
security-checked call. This design follows the pinned Linux 5.15
[socket implementation](https://github.com/torvalds/linux/blob/v5.15/net/socket.c),
[IPv4 send path](https://github.com/torvalds/linux/blob/v5.15/net/ipv4/af_inet.c)
and [iterator layout](https://github.com/torvalds/linux/blob/v5.15/include/linux/uio.h).
These source references are design evidence, not a substitute for loading and
calibrating the programs on the target kernel.

Query egress must corroborate that witness with the exact socket cookie,
transaction, server endpoint and captured user/wire query prefix. Changed bytes
or missing witnesses are failures. Responses require the same socket/transaction
and reversed IP addresses/ports. A concurrent duplicate key poisons that key;
the producer never chooses a caller by timestamp proximity, UID or configured
controller identity. The packet hooks never obtain a query caller from an ingress
softirq's current task. Caller attribution occurs at query time, before a child
can exit while waiting for a response.

The closed 1184-byte ABI has three distinct record types:

| Type | Evidence | Interpretation |
| --- | --- | --- |
| 1 | Caller-bound wire query plus matched response | Resolution outcome and returned addresses |
| 2 | Caller-bound failed socket-send attempt, with errno | Observed attempted query; no wire success or response |
| 3 | Caller-bound observed wire query, retained immediately | Query attempt; no resolution outcome is invented |

Unanswered queries therefore preserve their query bytes/caller, even though
resolution remains incomplete. Replay cross-checks type-1 query metadata against
its retained type-3 source where present; clean capture requires complete pairs.
Source loss stays failed with its original counters. The decoder retains socket
cookies, exact task/process birth times, query/response times, endpoints and raw
payloads. `network_dns_dynamic_capture` projects only actual resolution/failed-send
outcomes to typed network events; pending wire-query attempts remain separately
typed. It does not supply a fabricated successful outcome to an existing adapter.

The v0.2 terminal retains missing/conflicting witnesses, payload mismatches,
unsupported topology, identity-read errors, pending queries/callers/calls, ring
loss and userspace errors. `DynamicDnsCapture` retains that original terminal.
The old aggregate health schema cannot express all these counters and is not
silently reused. Source cleanliness and completeness of the workflow graph remain
separate. A declared clean terminal which disagrees with evidence is rejected.

The operating point is a 4 MiB ring with 25 ms userspace poll. Scope is explicitly
exact cgroup or target-and-descendants; the latter uses the existing kernel
cgroup-array predicate and inherited packet attachment. IP framing supports UDP
over IPv4 and IPv6 base headers at one frozen server port. The payload prefix is
bounded to 512 bytes and four input vectors. Oversized/truncated or unsupported
iterator/framing cases remain incomplete. DNS/TCP, IP fragmentation/IPv6 extension
headers, encrypted resolution and broader resolver topology are not admitted by
this candidate. The decoder supports bounded ordinary IN questions, compressed
response names, CNAME-linked addresses and EDNS OPT; unrelated additional
addresses do not become answers for the queried name.

The root-only engineering runner uses unrelated dropped-UID children, independently
observed while blocked before release. It compares PID/birth/cgroup/credentials/
namespace to actual raw records. Five cells exercise changing IPv4/IPv6 callers
in parent/nested cgroups (same transaction number on distinct sockets), a denied
send, an ambiguous outstanding key, a wrong response peer, an unanswered query,
and actual reader loss. The reader-loss cell uses the shared lifetime-pinned
pidfd pause machinery and 5000 real query/response exchanges; positive native
loss is required. Source quality may correctly fail while the engineering task
exits zero. Separate semantic replay checks retained evidence without signalling
or rerunning workloads. The package keeps full-workflow qualification and scientific
measurement false. This runner does not test separate network namespaces or
multi-process sharing of one socket; those are not platform claims from its cells.

See [deployment](07_deployment.md#dynamic-dns-caller-qualification) for builds and
the reviewed login-host administrative invocation. This is a calibration path,
not the ordinary user's job submission interface.

This document freezes the current raw semantic boundary for the AMBIT
`network-service` channel. It defines what a producer may report before a White Lion
capability probe selects Linux hooks. The current checkpoint is a portable semantic
model and adversarial tests, not a qualified collector.

The complete 1,814-test portable AMBIT suite passed after the first behavioral
calibration increment on 2026-10-12; 40 platform-gated tests remained expected
skips.

## 1. Observable boundary

The channel owns two kinds of observations:

1. name-resolution attempts and returned IP addresses; and
2. socket operations: bind, listen, connect, accept, send, receive, and shutdown.

These are separate facts.

```text
DNS query ----success----> returned address
   |                              |
   | no implied socket            | no implied service
   v                              v
name-resolution fact        address resource

connect attempt ----success----> established connection fact
      |                               |
      +----failure/denial------------> attempted operation only
```

A DNS answer does not prove a connection. A connection to a port does not prove the
application service behind it. Send or receive counts do not identify response
content or credential sensitivity. Those claims require their own evidence and
downstream joins.

## 2. Channel ownership

| Fact | Owning channel | Network interpretation |
|---|---|---|
| Create/remove/rename pathname-backed Unix socket object | filesystem | Not duplicated here |
| Bind/listen/connect/accept/send/receive/shutdown | network-service | One operation observation |
| Process birth/exec/exit | process-lifecycle | Initiator corroboration only |
| Secret or sensitivity label on endpoint/response | credential-context | Annotation; not another network operation |
| Slurm allocation or node placement | Slurm | Scope corroboration only |

Local Unix sockets remain network operations for communication behavior even when
their pathname object is also observed by the filesystem channel. The two records
describe different operations and may be joined; neither is copied into the other.

## 3. Raw record families

All current records use `ambit.network-sensor/v0.2`. The unqualified v0.1 draft was
superseded before a general producer or raw platform campaign existed because the
frozen matrix exposed three missing observables: socket identity across descriptor
reuse, network-namespace identity, and inflight entry/exit state.

```text
NetworkSensorRecord
|-- NetworkSensorContext
|     collector/platform identity
|     cgroup-v2 scope
|     transport configuration
|     bounded name/address capacities
|
|-- NetworkSocketEvent
|     task/process/cgroup/network-namespace identity
|     descriptor + stable socket cookie
|     operation + outcome + errno
|     local endpoint, when observed
|     remote endpoint, when required
|     bytes transferred for successful send/receive only
|
|-- NetworkNameResolutionEvent
|     task/process/cgroup identity
|     opaque query bytes
|     outcome + resolver code
|     zero or more returned IP addresses
|     explicit truncation flags
|
`-- NetworkSensorHealth
      socket entry/exit/pending counters
      submitted/received/written counters
      ring, ABI, and write-failure accounting
      started/snapshot/stopped/failed state
```

## 4. Endpoint identity

An endpoint contains address family, transport, address bytes, port where
applicable, Unix address type where applicable, and an explicit truncation flag.

| Family | Allowed transport | Address rule | Port rule |
|---|---|---|---|
| IPv4 | TCP or UDP | Canonical ASCII address | Required, 0–65535 |
| IPv6 | TCP or UDP | Canonical compressed ASCII address | Required, 0–65535 |
| Unix | stream or datagram | Opaque pathname, abstract, or unnamed bytes | Forbidden |
| Netlink | raw or datagram | Canonical network-byte-order `(protocol, port ID, multicast-groups)` tuple | Forbidden |

Raw Unix pathname observations preserve absolute or relative spellings. A relative
pathname needs a kernel path witness to establish a canonical endpoint identity.
Abstract addresses retain the leading zero byte. Unnamed addresses retain an empty
byte sequence. Names and Unix addresses preserve their original bytes.

Netlink is a distinct Linux kernel/userspace address family, not an IP transport.
The fixed 352-byte v0.3 record ABI encodes its endpoint address as a ten-byte,
network-byte-order tuple: two-byte protocol, four-byte port ID, and four-byte
multicast-group mask. Raw and datagram Netlink sockets remain distinct transports.
This representation is implemented and portable-codec tested, but is not platform
qualified until a dedicated Netlink calibration and a loss-free joint run pass.

This raw identity deliberately excludes:

- inferred DNS ownership;
- inferred application/service name from a port;
- local/cluster/external classification without a frozen topology source;
- credential sensitivity; and
- connection identity derived only from temporal proximity.

## 5. Attempt and outcome semantics

Every socket record preserves one attempted operation and exactly one outcome:

- `succeeded` requires `errno=0`;
- `denied` requires `EPERM` or `EACCES`; and
- `failed` requires a nonzero errno.

Successful send and receive records carry the observed byte count, including zero.
Other operations never carry a byte count. A remote endpoint is mandatory for
connect, accept, send, receive, and shutdown. Bind and listen carry only the local
endpoint. When both endpoints exist, their family and transport must agree.

Name resolution records use the resolver's result code rather than pretending it is
a kernel errno. Failed or denied resolution cannot contain successful answers.
Successful resolution may contain zero answers because the API result and answer
cardinality are distinct observations. Query and answer truncation are explicit.

## 6. Scope and identity

The contract supports one cgroup-v2 target in either exact or
target-and-descendants mode. Each event carries sensor instance, monotonic sequence,
boot-relative time, CPU, cgroup ID, network-namespace inode, PID, TGID, UID, GID, and
`comm` bytes. Every socket event additionally carries the syscall descriptor and a
positive kernel socket cookie. Descriptor equality does not imply socket equality;
the cookie and namespace prevent close/reuse from merging different sockets.

These fields support later joins; they do not alone establish logical actor identity.
The process channel remains authoritative for process lifetimes. The network
normalizer must use the same conservative strong-process binding policy already used
by the filesystem channel.

## 7. Loss accounting

Terminal health obeys:

```text
socket_entries_observed
    = socket_exits_observed + pending_socket_operations

socket_exits_observed + name_queries_observed
    = events_submitted + ring_reservation_failures

events_received <= events_submitted

events_written + ABI_rejected + write_failures
    <= events_received
```

A clean `stopped` result additionally requires zero pending socket operations, zero
ring loss, zero ABI rejection, zero write failure, every submitted event received,
and every received event written. A failed terminal record retains its counters and
an error code; a positive pending count proves an entry without a joined exit rather
than treating interruption as an empty trace. A started record has explicit zero
counters; absence of a health record is never equivalent to an empty trace.

## 8. Capability probe boundary

The read-only v0.1 capability probe is implemented and was executed on
`white-lion-node3` on 2026-10-12. It tests each candidate independently: open the BPF
object, disable every other program, load the selected program, and attach it.
Connect, bind, and send-to entry candidates also contain a minimal sockaddr-family
read so verifier/helper compatibility is tested rather than inferred from attachment
alone.

```text
one candidate
     |
     v
open object -> select only this program -> load -> attach -> destroy link
                    |                       |
                    |                       +-- optional minimal sockaddr read
                    v
             exact stage status
```

The 28 frozen candidates cover entry and exit tracepoints for connect, bind, listen,
accept4, sendto, recvfrom, and shutdown, plus fentry and LSM candidates for bind,
connect, listen, accept, sendmsg, recvmsg, and shutdown. Results use
`ambit.network-capability-probe/v0.1` and preserve the exact first failed stage;
later stages are explicitly not attempted.

This probe answers only whether the hook/helper formula can load and attach. It does
not prove that emitted endpoints, return values, byte counts, cgroup scope, or
namespace behavior are correct. It also freezes
`dns_semantic_source=not-tested-by-kernel-hook-probe`: DNS is not silently inferred
from socket activity.

All 28 frozen candidates loaded and attached successfully on Linux
5.15.0-194. The exact build digests are:

```text
probe:       7a928b3d3a745fa440d823adf1d5b2c78ec4bf7f8c33b096f9bafabb3eb99384
BPF object:  f4777ddd1051e8a4795b3193c56beb7481dbbd4755514a6150464c379f843d70
provenance:  baaa36f879395ed02282d1f628567321d9538e4f6bd783db1e6806f7f120315e
archive:     6d55424dc4f4316950214c1bf5b4a131aff3d38c3cc6623b9134ef3b8282ffcc
```

The sealed source run is `network-capability-probe-20261012-001`. The preservation
archive verified both on White Lion and after local transfer.

### 8.1 DNS packet-hook capability boundary

DNS needs a separate capability boundary because the 28-operation probe tests
socket syscalls and security hooks, not packet visibility. The locally implemented
`ambit.network-dns-capability-probe/v0.1` candidate tests cgroup-v2 ingress and
egress packet programs independently. Each selected program performs one bounded
12-byte packet-prefix read, attaches to a dedicated empty cgroup, and is detached
before the cgroup is removed.

```text
cluster-neutral source
         |
         v
per-kernel BTF build
         |
         v
dedicated empty cgroup-v2
         |
         +-- egress: open -> select -> load -> attach -> detach
         |
         `-- ingress: open -> select -> load -> attach -> detach
                              |
                              v
                exact stage statuses only
                              |
                              v
          dns_semantic_source=not-yet-calibrated
```

This boundary deliberately does not generate traffic. A successful candidate proves
only that the exact program can load, use `bpf_skb_load_bytes`, and attach on that
kernel/cgroup topology. It does not prove Ethernet/IP/UDP/TCP parsing, port 53 or
encrypted-DNS coverage, query/response pairing, resolver ownership, answer
semantics, cgroup attribution, namespace visibility, truncation behavior, or loss
accounting. Those remain obligations of the subsequent controlled DNS calibration.

The source and canonical result contract are cluster-neutral. Every target cluster
must nevertheless rebuild against its admitted kernel BTF and run this probe. A
different attach topology requires a new versioned adapter and its own calibration;
unsupported load or attach stages remain explicit and fail closed.

White Lion run `network-dns-capability-probe-20261013-001` passed both frozen
candidates on `white-lion-node3`: ingress and egress each opened, selected, loaded,
and attached with all stage statuses zero. The exact build digests are:

```text
probe:       f429985abec9b255fc607aa6d907009481c84593600e6140620cbb37184b15c2
BPF object:  9a67d3c690736764e7df746a74b358fd97851ad45b9eb30144b254e41daac658
provenance:  aef80e08bd1dcd54d9ed4c24614eee33f6f0f59a274b4ef514f1bf5b7d12260b
```

The sealed source manifest digest is
`16f34bb5e122e3b1b160ea9134f27daa29310e24f1912eb979ff49c3f37592c5`.
The archive verified on White Lion and after local transfer with preservation
manifest digest
`dfd2f2f7f15728d52097ecdce21fe3396d3e64c589db55851f994c4cfcad0479`.
This qualifies only load/attach/helper compatibility for these two formulas on the
recorded kernel boundary. It does not change
`dns_semantic_source=not-yet-calibrated` or satisfy a DNS matrix cell.

### 8.2 Controlled DNS calibration sensor candidate

The host-sensor half of the behavioral calibration is now locally implemented. Its
fixed 1,120-byte ABI preserves up to 511 bytes of each query and response DNS payload
(with explicit truncation in the 512-byte ABI fields),
query-process identity, cgroup identity, a trusted namespace identity supplied by
the launcher, timing, CPU, credentials, and command name. White Lion's cgroup-skb
program type does not admit current-task identity helpers. The trusted launcher
therefore proves that the blocked dedicated cgroup contains exactly one workload,
snapshots its PID/TGID/UID/GID/comm and namespace from `/proc`, and binds those values
into the BPF configuration before release. The eBPF formula attaches to that exact
cgroup, accepts only IPv4/UDP traffic for the controlled server port, and joins the
response to its query by transaction ID.

```text
workload cgroup egress                         workload cgroup ingress
query packet                                         response packet
     |                                                      |
     v                                                      v
exact cgroup + server-port gate                     server-port response gate
     |                                                      |
     +---- pending[transaction ID] ---- exact join ----------+
                                |
                                v
                    fixed binary query/response record
                                |
                    strict independent wire projection
                                |
          success / no-answer / DNS failure (narrow calibrated profiles)
```

The native collector attaches both programs to the exact cgroup, writes raw records
without replacement, and reports queries, responses, pending entries, submitted
events, ring loss, userspace receipt, ABI rejection, and write failure separately.
It reports `clean` only when every owned boundary agrees and no pending query or
loss remains. The independent Python projection accepts one canonical IN/A or
IN/AAAA question, exact transaction/question agreement, bounded A/AAAA answers,
explicit response code, and explicit truncation; compression or unsupported answer
shapes fail closed in this first formula.

PID/TGID and credentials in this calibration are launcher-bound subject metadata,
not values read from packet-hook current-task context. That distinction is part of
the capture contract and must remain explicit in any later production mapping.

The candidate now includes a deterministic loopback UDP server, a separately
implemented workload truth producer, a root-only cgroup executor, explicit cgroup
and network-namespace topology binding, exact sensor-versus-workload comparison,
and a write-once Ansible campaign for success, valid no-answer, and NXDOMAIN. A
read-only campaign verifier checks exact manifest coverage, rebuilds every canonical
stream from the sealed raw record and terminal record, reruns the independent cell
validator, and requires exact agreement with every stored result.

White Lion run `network-dns-calibration-20261013-004` platform-qualified these three
controlled profiles on `white-lion-node3`. Each recomputed to one exact event with
no failures. The read-only verifier rebuilt every JSONL stream from its sealed raw
and terminal inputs and verified recursive manifest digest
`2fbf93a24046edcfecc1d211354397a2379c6e0ad6dd1c3b00e2a112e138ed95`.
The preservation package passed both remote and transferred-local verification with
manifest digest
`e5d3ac2f4001a11c2412456b5405fbfbe814d8087919ea54c57d5904913c4b02`.
This qualifies only exact-cgroup, host-namespace, controlled IPv4/UDP IN/A success,
no-answer, and NXDOMAIN—not arbitrary resolvers, TCP DNS, encrypted DNS, truncation,
other record types, other namespaces, normalization, or the network channel.

After White Lion selects viable hooks, behavioral calibration must separately test:

- connect entry and return with sockaddr retention;
- bind, listen, accept, and shutdown visibility;
- send/receive visibility and byte-result attribution;
- IPv4, IPv6, pathname Unix, abstract Unix, and unnamed Unix address extraction;
- cgroup-v2 exact and descendant filtering;
- failed and denied operation results;
- DNS visibility, including whether a trusted host/external source can preserve
  query-to-answer semantics without workload instrumentation;
- ring loss under calibrated concurrency; and
- Apptainer namespace behavior.

If DNS cannot be observed reliably from the trusted host boundary, the channel must
report that limitation and narrow its claims. Command strings, library presence, or
packet timing may not be used as substitute proof.

## 9. Frozen minimum qualification matrix

The v0.1 qualification-plan schema now materializes 92 canonical private write-once
cell files. Thirty regular profiles run three times each; loss and interruption are
single explicit sentinels. This freezes minimum coverage before the general producer
and executor exist, preventing a later implementation from selecting only its easy
cases.

```text
92 cells
|
+-- 3 repeats x 30 regular profiles
|   +-- IPv4/IPv6/Unix connect, bind, listen/accept, transfer, shutdown
|   +-- success, refused, unreachable, and permission-denied outcomes
|   +-- pathname, abstract, unnamed, and truncation behavior
|   +-- exact, descendant, and outside-cgroup scope
|   +-- concurrency, rapid churn, and descriptor reuse
|   +-- isolated Apptainer network namespace
|   `-- DNS success, no-answer, and failure from trusted DNS evidence
+-- 1 deliberate ring-loss sentinel
`-- 1 interrupted-inflight sentinel
```

Port reuse, file-descriptor reuse, PID reuse, and address repetition must not merge
distinct operations. The exact tuple used for connection correlation will be frozen
only after capability evidence shows which kernel identities are stable.

Each cell fixes its evidence source, cgroup matching rule, namespace boundary,
attempt count, ring capacity, and drain interval. DNS cells require `trusted-dns`;
all socket cells require `kernel-socket`. Kernel socket activity is never promoted to
a DNS observation. The matrix is an obligation list, not qualification evidence:
the executor remains to be implemented. The workload-truth, per-cell result, and
topology schemas now exist, and every profile has a data-expressible semantic rule.
An independent campaign aggregator now verifies every cell's immutable manifest,
recomputes the frozen matrix outcome, and binds every result digest. The executor
must collect the topology evidence described below.

## 10. Current implementation and next gate

Implemented in this increment:

- `src/ambit/schemas/network_sensor_records.py`;
- `src/ambit/storage/jsonl_network_sensor_records.py`;
- `src/ambit/network_capability_probe.py` and its independent CLI;
- the isolated Linux/eBPF capability-probe producer and reproducible build script;
- a one-node, immutable-evidence White Lion Ansible playbook;
- a focused IPv4/TCP connect entry/exit join calibration with a frozen 120-byte ABI,
  static truth-producing workload, root runner, independent validator, reproducible
  build, and immutable one-node playbook;
- a frozen 92-cell minimum behavioral qualification plan with canonical private
  write-once serialization and fail-closed generation;
- canonical workload-truth and per-cell result records with private write-once
  result storage;
- a static Linux workload for the first real producer slice,
  `connect-ipv4-tcp-success`, which records its actual socket cookie, cgroup ID,
  network-namespace inode, endpoints, and monotonic interval in the canonical
  workload-truth schema; it rejects every other profile rather than representing
  unimplemented coverage as a pass. It has separate readiness and release gates,
  so a collector can attach after workload setup but before its only `connect`;
- a frozen 128-byte binary ABI and independently tested decoder for that same
  successful IPv4/TCP connect slice. It preserves the remote endpoint, cgroup and
  network-namespace identities, socket cookie, process credentials, and
  entry/exit timing. This ABI plus decoder alone is not collected platform evidence;
- the eBPF kernel program for this slice joins syscall-enter file-descriptor identity,
  the socket-security hook's cookie/remote-address/namespace identity, and
  syscall-exit success; and a narrow privileged collector attaches exactly those
  hooks, preserves only valid fixed-size records, and writes explicit loss
  accounting. An independent finalizer converts only a complete, internally
  consistent raw capture into canonical JSONL (or emits an explicit failed terminal
  health record for otherwise representable incomplete evidence). Its one-cell
  Linux executor creates the measured cgroup, waits for collector readiness, moves
  the workload before its explicit release, and finalizes the raw stream. The
  one-node trusted-launcher wrapper verifies input digests, checksums every sealed
  evidence file while excluding its temporary manifest, freezes those files
  read-only, and publishes the result atomically. Its one positive platform cell is
  recorded below; complete channel qualification remains required;
- a separately versioned 224-byte v0.2 connect ABI, decoder, eBPF producer, strict
  collector, and canonical finalizer. It retains failed syscall outcomes and
  distinguishes IPv4, IPv6, pathname Unix, and abstract Unix stream remote
  endpoints. The v0.2 producer uses a new map/program namespace and a separate
  build, so it cannot reinterpret the qualified v0.1 bytes;
- a release-gated static v0.2 workload and root-only Linux executor for eight
  deterministic cells: IPv4 and IPv6 TCP success/refusal, IPv4 TCP unreachable,
  pathname and abstract Unix-stream success, plus controlled permission denial. A
  one-node Ansible launcher
  verifies all input digests, runs
  every cell, records its exact topology, independently compares sensor evidence to
  workload truth, requires a passing result, seals a recursive manifest, freezes the
  evidence, and publishes it atomically. White Lion run
  `network-connect-qualification-v02-20261012-005` qualified all eight cells as
  recorded below;
- a separate qualification-only `cgroup/connect4` policy and loader. The policy is
  never part of the production observer. It is attached only to the exact transient
  cgroup, admits nonmatching traffic, denies only IPv4/TCP loopback connect, and is
  removed before evidence finalization. Its object and loader digests plus cgroup
  identity are sealed in `denial-policy.json`;
- a narrow v0.3 IPv4/TCP shutdown producer, strict collector, static truth workload,
  root-only executor entry point, reproducible build, and single-node immutable
  launcher. Its object excludes bind/listen/accept programs, joins exactly connect
  and shutdown, and carries the successful connect endpoint to shutdown through a
  `(tgid, fd)` map while independently recovering socket cookie, namespace, and
  transport at both security hooks. Its narrow White Lion qualification is recorded
  below;
- a separate connect-only v0.3 stress producer and strict collector with static
  profiles for 64 simultaneously open sockets, 128 rapid socket lifetimes, and 64
  connections that must reuse descriptor numbers without reusing socket cookies.
  Its build and manifest-last single-node launcher are qualified on White Lion;
- separate v0.3 loss and interruption objects, collectors, static workloads, a
  root-only executor, reproducible build, and manifest-last launcher. The loss cell
  fixes a 4 KiB ring, one-second initial drain delay, and 16,384 completed connects;
  the interruption cell proves the workload is blocked in x86-64 `connect(2)` from
  `/proc/PID/syscall` before stopping the collector. These two cells are locally
  implemented and qualified on White Lion for the frozen source boundary;
- exact independent sensor-to-truth comparison plus explicit profile validation for
  operation sets, endpoint protocols/address types, outcomes, cgroup identity,
  descriptor/socket-cookie behavior, transfer counts, truncation, DNS answer shape,
  deliberate loss, and interrupted-inflight behavior;
- a v0.2 raw identity/accounting correction adding network namespace, descriptor,
  socket cookie, and entry/exit/pending counters before general producer evidence;
- public schema exports; and
- semantic, canonical-stream, probe-contract, source, and playbook tests.

Not yet implemented or qualified:

- production producer support beyond the qualified connect, bind,
  bind/listen/accept, datagram-transfer, narrow shutdown, and connect-stress
  subsets;
- execution of the complete frozen campaign, including negative, scope, concurrency,
  namespace, and remaining DNS cells;
- White Lion qualification of the locally implemented normalization, process-binding,
  and graph-projection chain;
- White Lion qualification of local job-graph v0.3 composition and bundle admission;
  and
- channel-level platform qualification.

The focused calibration passed on `white-lion-node3` as sealed run
`network-connect-calibration-20261012-001`. One workload-declared PID/TGID `225950`,
cgroup ID `75488`, loopback address `127.0.0.1`, ephemeral server port `56179`, and
successful return matched one loss-free eBPF entry/exit record. The record digest is
`613c55dcba67f6b4c48fe8d19acb6e4117d4e8362c74ae1c41b7971223a33782`
and the independent workload-result digest is
`419ff647c47700de8f8a559d6db2f973f68b5b2b704b004268e7abe9703c7818`.
The preservation manifest digest
`43a15299a9414ac501cad9836928bbe6f270e630ebc706e395a29a5f65682785`
verified on White Lion and after local transfer.

This result qualifies only the narrow successful IPv4/TCP connect formula. It does
not qualify a production collector. The matrix coverage boundary is now frozen; the
immediate next gate is to implement its general workload/producer execution without
weakening or skipping any cell.

The general collector's first controlled platform execution then passed as
`network-connect-qualification-20261012-004` on `white-lion-node3`. The executor
placed the release-gated workload in its exact transient cgroup before the only
connect, the collector terminal recorded one kernel operation and one written and
userspace-received record, and every rejected-record and loss counter was zero.
The canonical `network.jsonl` has exactly four records: context, initial health, one
socket event, and terminal health. The sealed `network.raw`, `network.jsonl`,
`workload.json`, and `collector-terminal.json` all passed the root `SHA256SUMS`
verification. This adds platform evidence for that single producer slice only; it
does not advance the 92-cell matrix, DNS coverage, or channel readiness.

The separate v0.2 connect producer then passed its six deterministic cells on
`white-lion-node3` as run
`network-connect-qualification-v02-20261012-003`. IPv4 TCP success and refusal,
IPv6 TCP success and refusal, pathname Unix-stream success, and abstract
Unix-stream success each produced exactly one canonical socket event. Every cell
ended with terminal status `stopped`, independent workload-versus-sensor validation
returned `pass`, and every failure list was empty. The admitted build identities
were:

- collector: `6698b16df40f6014d7fac45f9b3484ea4f47b4b34e595268bda0c97e0bda994c`;
- eBPF object: `50dd06b1bf91d04e62539fb359d72e3de5bfd29202aa9a1c97305aca76cf55ff`;
- workload: `fecc18656a80c3b5c548a9c34bfba32b518cc66d4c0c964e96c8884d565f2829`.

The recursive campaign manifest verified before publication. The preservation
archive then verified both on White Lion and after local transfer; its
`SHA256SUMS` digest is
`af888bd8a0239af93b16cd23c6e2e03c90449ef0b196b6db7269d3d65e3cbfda`.
This qualified those initial six connect cells. It did not qualify unreachable,
permission-denied, other socket operations, stress/scope/lifecycle cells, DNS, the
complete 92-cell campaign, normalization, graph integration, or the network channel
as a whole.

The seventh deterministic producer cell implements IPv4/TCP
unreachable. Its socket is explicitly bound to loopback, enables `SO_DONTROUTE`,
and targets `224.0.0.1`, so no host route is added or changed. A bounded White Lion
probe established that this TCP connect returns `ENETUNREACH` immediately; the
earlier TEST-NET candidate timed out and was rejected. The workload
accepts only `ENETUNREACH` or `EHOSTUNREACH`, records the actual errno as truth, and
the existing independent validator requires that exact failed outcome.

White Lion run `network-connect-qualification-v02-20261012-004` then sealed all
seven cells together. Each cell produced exactly one event, terminal status
`stopped`, disposition `pass`, and an empty failure list. The unreachable event and
workload truth agreed on IPv4 address `224.0.0.1` and result code `101`
(`ENETUNREACH`). The admitted build identities were:

- collector: `6698b16df40f6014d7fac45f9b3484ea4f47b4b34e595268bda0c97e0bda994c`;
- eBPF object: `56233477d0215495c0d7eba5952d44a36884fd1ecbb1ad66de8300a9cb874227`;
- workload: `4e06bfc67d7b0c8ba6049e00a7e0ece1128e94bcbe43afe85114b901199202e2`;
- cgroup probe: `a2d568f473c61c57f393be6637b6ed86084442e36bec0f2d559471bb9eef6908`.

The recursive campaign manifest verified before publication. The preservation
archive verified on White Lion and after local transfer; its `SHA256SUMS` digest is
`4ba0439a630257d06623923f1228731c845833996ecbbcfefea5564eab7bf82c`.
This qualifies only the seven listed connect cells, not permission denial, the
remaining matrix, normalization, graph integration, or the network channel.

The controlled denial lifecycle keeps measurement and enforcement separate:

```text
trusted qualification executor
        |
        +--> tracepoint/fentry observer ------> raw connect evidence
        |
        +--> temporary exact cgroup
                 |
                 +--> test-only connect4 policy --deny--> one workload connect
                                                    |
                                                    +--> EPERM workload truth

after the syscall: detach policy -> stop observer -> compare -> seal
```

The denial workload targets a private loopback endpoint. It accepts only `EPERM`
or `EACCES` and labels that outcome `denied`; refusal or another failure cannot pass.
The policy process must publish readiness before workload release and exit cleanly
after explicit detach. The executor records the policy object and loader hashes,
effect, exact cgroup ID/path, and detach disposition.

Before platform execution, independent White Lion builds `008` and `009` reproduced
all six executable and eBPF artifacts byte-for-byte. The admitted build `008`
identities were:

- cgroup helper: `a2d568f473c61c57f393be6637b6ed86084442e36bec0f2d559471bb9eef6908`;
- observer collector: `6698b16df40f6014d7fac45f9b3484ea4f47b4b34e595268bda0c97e0bda994c`;
- observer eBPF object: `16905990c3425ddf5c841eac1c085af741ee0e84dfb3047faf3f5be52f4c1c02`;
- workload: `1401a8d6ff343f6f98285fb5b7234d0b06ea47d56cafc4f0426a2e34f40c6f5a`;
- denial-policy loader: `b52d377d5257804450ce02e99105bf6b17ea479e22d0d6263c846ae8d1875c42`;
- denial-policy eBPF object: `1c4115d9ac21e54a64af7f660036c8f261d7ab01773989b0ba841f443e976297`.

A bounded denial-only run first proved the lifecycle independently. White Lion run
`network-connect-qualification-v02-20261012-005` on `white-lion-node3` then sealed
the complete eight-cell subset. Every result had disposition `pass`, one observed
event, terminal status `stopped`, and an empty failure list. The denial event and
workload truth agreed on outcome `denied` and errno `EPERM` or `EACCES`; its policy
record had disposition `attached-and-removed`. The recursive campaign manifest
verified before publication. The preservation archive verified both remotely and
after local transfer, with `SHA256SUMS` digest
`2a24bc80b2a42c8a7bd782b19aadb362355a5082161472585338bca6ec4f0669`.
This qualifies the eight deterministic connect cells only. It does not qualify the
remaining frozen matrix, normalization, graph integration, or the network channel.

### Generic socket-operation v0.3 foundation

The next increment replaces per-operation raw layouts with one fixed 352-byte ABI
capable of representing all non-DNS operation kinds already frozen in the semantic
schema:

```text
syscall entry --------------------------+
  process + cgroup + endpoint arguments |
                                         +--> joined v0.3 record --> canonical event
security_socket_* ----------------------+              |
  cookie + network namespace + transport               +--> explicit loss counters
syscall exit ---------------------------+
  errno + result + transfer byte count
```

Local and remote endpoints have independent family, address form, port, length, and
Unix truncation state. Transfer-byte presence is separate from a zero byte count.
The first producer uses `sys_enter_bind`, `security_socket_bind`, and
`sys_exit_bind`; it observes only the exact configured cgroup and emits one joined
record for every admitted completed bind. The strict collector rejects malformed
headers, padding, endpoint shapes, operation shapes, and accounting disagreement.

The v0.3 strict collector recognizes only canonical Netlink raw/datagram endpoint
tuples; it neither treats them as IP nor silently drops them. The first joint
seven-channel White Lion run that exposed this boundary retained 35 scoped
`AF_NETLINK` operations as unsupported-family loss. That retained run is
non-qualifying evidence; it does not establish Netlink coverage.

Three release-gated workloads and an independent executor cover IPv4/TCP,
IPv6/TCP, and pathname Unix-stream bind. Each records socket cookie, network
namespace, descriptor, PID/TGID, exact local endpoint, and monotonic interval as
workload truth. Per-cell evidence is sealed before a recursively sealed, atomically
published campaign. White Lion run
`network-bind-qualification-v03-20261013-002` on `white-lion-node3` qualified all
three cells. Each produced exactly one event, terminal status `stopped`, disposition
`pass`, and no failures. Independent recursive verification passed with
`SHA256SUMS.root` digest
`bb2a3c7e15ae88c338374dac3a69377d996d94f7dd38700d572b244927a65f88`.
This qualifies only the three deterministic bind cells, not the remaining matrix or
the network channel.

The next tranche reuses the identical v0.3 ABI for the complete server-side socket
lifecycle. One eBPF object joins bind, listen, and `accept4` entries, security hooks,
protocol-specific successful accept returns, and syscall exits. A bound-socket map
carries the independently observed local endpoint into listen; the accept join binds
the returned descriptor and accepted socket cookie to the peer endpoint written by
the kernel. Its three controlled profiles cover IPv4/TCP, IPv6/TCP, and pathname
Unix-stream servers.

White Lion run `network-listen-accept-qualification-v03-20261013-003` on
`white-lion-node3` qualified all three profiles. Each cell independently matched
exactly three events—bind, listen, and accept—against workload truth, ended with
terminal status `stopped`, and reported no failures. Recursive checksum verification
passed with `SHA256SUMS.root` digest
`8797a658ade483a0e0920fb155c89e577bbeacc70f895b275b7feffde2d8c047`.
This result qualifies only these three deterministic server-lifecycle cells.

The next local tranche uses the same ABI for completed datagram transfers. One eBPF
object joins `sendto`/`sendmsg` and `recvfrom`/`recvmsg` entry, socket-security
enrichment, and exit observations while retaining bind coverage for the receiver
endpoint. `recvmsg` re-reads the user `msghdr` at exit to obtain the kernel-written
peer length and rejects a changed peer-buffer pointer; a peerless receive may reuse
only a previously observed connected endpoint. Successful
send and receive records carry the exact kernel return byte count; a zero count is
represented separately from a missing byte count. Five release-gated workloads
cover IPv4/UDP, IPv6/UDP, and pathname, abstract, and unnamed Unix datagrams. Every
cell must independently match exactly one bind, one send, and one receive against
workload-declared descriptor, socket cookie, endpoint, namespace, outcome, and byte
count. Per-cell evidence and the campaign are sealed before publication. White Lion
run `network-transfer-qualification-v03-20261013-001` on `white-lion-node3`
qualified all five profiles. Each cell independently matched exactly three events—
bind, send, and receive—ended with terminal status `stopped`, and reported no
failures. Recursive checksum verification passed with `SHA256SUMS.root` digest
`08e0770ea19d4a09950c979868145e232c89c24dd40c60d961b760282c155498`.
This qualifies only these five deterministic datagram-transfer cells.

A syscall entry is only a candidate operation. The producer increments its terminal
entry accounting only after the corresponding socket-security hook has proved that
the descriptor is a socket. This prevents a `send*` or `recv*` invocation on an
ordinary descriptor from being misreported as missing network evidence. A real
socket detail failure still increments the explicit failure ledger and makes the
terminal result incomplete. The transfer object also retains verified successful
`connect(2)` endpoint state in its own map set—not as duplicate transfer output—so
subsequent peerless transfer calls resolve to the actual connected endpoint.

An `AF_UNIX` `socketpair(2)` is connected without a `connect(2)` syscall. When its
creation is in scope, the producer retains peerless transfer and shutdown state
only after the LSM socketpair hook has verified two Unix sockets and syscall exit
has supplied both installed descriptors. Both descriptors are bound to the
canonical unnamed-Unix endpoint form. A descriptor may also be inherited from a
launcher that created the pair before cgroup admission; in that case the in-scope
socket-security hook derives its peer directly from the kernel Unix socket rather
than treating out-of-scope creation as observed. A failed receive has no
trustworthy user peer buffer; it is emitted only when verified connected state or
the in-scope kernel peer supplies it. Other socketpair families, unresolved peers,
and all capture failures remain explicit loss rather than inferred coverage.

The same inherited-descriptor rule now covers connected IPv4, IPv6, and Netlink
sockets. The in-scope socket-security hook may recover an IP destination only when
the kernel socket state is connected; Netlink recovery additionally requires the
kernel `NETLINK_CONNECTED` state and reads the destination port ID and group from
the Netlink socket, converting the kernel's one-based group index back to the
canonical `sockaddr_nl` multicast mask. An explicit returned userspace peer remains
authoritative. If reading that peer fails, the operation is retained only when the hook already
captured a verified connected kernel peer. An unconnected or otherwise unresolved
peer remains terminal loss. This is implemented behavior awaiting a fresh White
Lion build and qualification; it does not retroactively qualify retained failures.

The shutdown tranche deliberately uses a narrower eBPF object than the server and
transfer tranches:

```text
sys_enter_connect ------> pending remote endpoint ------+
security_socket_connect -> socket cookie/netns/TCP -----+--> connect event
sys_exit_connect --------> outcome; persist (tgid,fd) --+
                                                        |
                                                        v
sys_enter_shutdown -----> recover persisted endpoint ---+
security_socket_shutdown -> same socket identity -------+--> shutdown event
sys_exit_shutdown -------> exact outcome ----------------+
```

Shutdown first reuses a verified in-scope `connect(2)` endpoint when one is
available. Its absence is not itself a loss: this preserves the separate
kernel-peer fallback for an inherited AF_UNIX descriptor, whose creator was
outside the measured cgroup.

The shared exit join also distinguishes a candidate syscall from an observed
socket operation. A missing pending entry is join loss only when socket-hook detail
proves the operation reached the owned socket boundary. An exit with neither that
detail nor a pending join is discarded as an unverified candidate; genuine detail,
map, peer, and ring failures continue to fail closed. Connect-entry argument
capture failures are likewise retained as pending candidate state and charged only
if `security_socket_connect` verifies the socket operation. A candidate that never
reaches that hook contributes neither an operation nor loss.

When syscall-entry userspace address capture fails but the connect hook verifies
the operation, recovery reads the kernel-owned address without a variable helper
size or a maximum-size over-read. It first reads the two-byte family, then the exact
fixed IPv4, IPv6, or Netlink extent. Unix abstract names are copied through bounded
single-byte reads and pathname names through the bounded string helper. A decoded
endpoint clears the deferred entry failure; an unsupported or unreadable endpoint
remains explicit loss. The syscall-entry userspace decoder follows the same bounded
rule: it reads the family first and then only the exact family extent, so a valid
short sockaddr at a readable-memory boundary is not rejected by an unconditional
110-byte probe. Fixed-width IPv4, IPv6, and Netlink decoding also accepts a larger
logical length because it still reads only the required 16, 28, or 12 bytes; the
scratch-capacity upper bound applies only to variable-length Unix addresses.
Separately, the strict userspace v0.3 collector accepts an
all-zero remote endpoint only for `receive`, matching the frozen peer-optional
semantic rule; the exception is not available to connect, accept, send, or
shutdown. If both entry decoding and hook recovery reject a verified connect, its
exact sockaddr family is added to a separate bounded connect-recovery ledger;
genuinely unsupported families also enter the existing unsupported-family ledger.
The exact hook address length is retained in a second bounded recovery ledger so a
short or oversized logical length can be distinguished from a fixed-width body-read
failure. The operation remains terminal loss, and neither diagnostic silently
reinterprets it as a peerless connect.

The static workload creates the loopback server inside the measured cgroup, but the
shutdown object contains no bind, listen, or accept programs. Therefore setup cannot
inflate the required two-event truth. The validator requires one successful connect
and one successful shutdown with the same descriptor, socket cookie, namespace,
remote endpoint, and no byte-count claim. White Lion run
`network-shutdown-qualification-v03-20261013-001` passed with exactly two events and
exact descriptor, socket-cookie, namespace, endpoint, and outcome agreement. The
terminal record was clean with every loss/error counter zero. The recursive campaign
manifest digest is
`ce9f3db42da0872d8b7493a512087e52bb3b2df79ec988dba98dbaa0a0e8132c`;
the remotely and locally verified preservation manifest digest is
`bac4f1b3723ca94250d54a95c0d5b5f645f8d425e9af7e8918f8fd0f7398e3eb`.

The qualified subsets do not yet qualify scope, namespace, loss, interruption,
DNS, normalization, integration, or the network channel as a whole.

The connect-stress tranche isolates stress from server setup by compiling only the three
connect hooks. `concurrent-sockets` keeps 64 client and accepted sockets alive at
once and requires 64 distinct descriptors and cookies. `rapid-socket-churn` creates
and closes 128 lifetimes and requires 128 distinct cookies. `fd-reuse` creates 64
lifetimes, requires 64 distinct cookies, and also requires at least one repeated
descriptor number. All three use the normal 256-KiB ring and one-millisecond drain
contract. The strict collector accepts only v0.3 connect records; the independent
validator still compares every endpoint, outcome, cgroup, namespace, descriptor,
and cookie to workload truth. White Lion run
`network-connect-stress-qualification-v03-20261013-001` passed all three cells on
`white-lion-node3`: the cells respectively recorded 64, 128, and 64 events with an
equal number of unique cookies; concurrency retained 64 unique descriptors, while
churn and descriptor reuse each reused one descriptor number sequentially. Every
terminal record was clean with all loss/error counters zero. The recursive campaign
manifest digest is
`0243ad3b01199f4c8593ecbc680540caa8f6d46ecb27e0beae56cbde32d33eef`;
the remotely and locally verified preservation manifest digest is
`1c48ef3fc492fb5e7c9dc5c420836c3e057b9ed6673ace2735988282347699a9`.
This qualifies those three exact-cgroup IPv4/TCP stress cells only.

The next bounded tranche separates inclusion from exclusion at the cgroup boundary:

```text
descendant-scope                         outside-scope

target cgroup [admitted]                 target cgroup [admitted]
       |                                         |
       `-- child [admitted, workload]     sibling cgroup [workload, excluded]
                    |                                |
                 connect                         connect
                    |                                |
              exactly 1 event                    0 events
```

The connect-only BPF object uses an explicit two-entry admitted-cgroup map for the
frozen descendant topology; it does not infer ancestry from path strings. The
outside cell uses exact target matching and independently proves that its workload
cgroup is neither the target nor a child. The workload truth still declares the
outside operation, so an empty sensor stream demonstrates exclusion rather than an
idle test. Target/workload IDs and paths are sealed in topology evidence and checked
again by the independent validator. White Lion run
`network-scope-qualification-v03-20261013-001` passed both cells on
`white-lion-node3`. The strict child (`87873` under target `87824`) produced exactly
one event; the outside sibling (`87938` beside target `87889`) completed its declared
operation while the sensor stream stayed clean and empty. Every loss/error counter
was zero. The recursive campaign manifest digest is
`5d6ed458dab89ffc7e8695b0b32497ccd9594036644042e7cf038b86a325b0ae`;
the remotely and locally verified preservation manifest digest is
`62cc48d6cb5c87dfa4d03805b373d1c0303628d0aa3577934ff6b36589f0b20f`.
This evidence qualifies only the frozen admitted-child and outside-sibling cells;
it does not establish arbitrary dynamic descendant discovery.

The namespace tranche keeps collection outside the container boundary:

```text
host network namespace                  Apptainer network namespace

trusted eBPF collector                  static loopback workload
         |                                      |
         +------ exact workload cgroup ---------+
         |                                      |
   host netns inode                    isolated netns inode
         |                                      |
         +---------- must differ ---------------+
```

The Apptainer executable and SIF are digest-pinned inputs. The container is started
with `--net --network none`; its workload creates both ends of one loopback TCP
connection, so the cell does not depend on an external network. The trusted host
sensor observes the operation through the same connect-only v0.3 ABI. The contained
executable first publishes its host PID through a private inherited rendezvous and
waits. The executor verifies that PID's executable device/inode, process start time,
and network-namespace inode through host `/proc`, moves that single process into a
dedicated AMBIT child cgroup, and verifies its unified-cgroup path and ID. Only then
does it start the collector on that exact worker cgroup and release the connect. The
verified binding is sealed as `contained-subject.json`. The release
also supplies the independently resolved cgroup ID used in workload truth, preventing
the launcher cgroup from being mistaken for the contained execution cgroup.
Independent validation requires event/truth identity agreement and requires the
workload network namespace inode to differ from `/proc/self/ns/net` as observed by
the executor. White Lion run
`network-namespace-qualification-v03-20261013-002` qualified this exact cell: PID
`237317`, cgroup ID `88877`, and contained namespace inode `4026532307` agreed across
the sealed subject, workload truth, and one loss-free event, while the independently
observed host namespace inode was `4026531840`. The recursive campaign-manifest
digest is `843619fcd12979fd91baeb1561532b0dacc8d4052674fbd364d6f6dc9c1d730c`;
the remotely and locally verified preservation-manifest digest is
`7a76fa3a32cee2e166834eae9ec56d45fe344bc8820298956de0287b12ff9b61`.
This qualifies only the frozen single namespace cell, not arbitrary container
topologies or the complete network channel.

The fault tranche makes expected evidence failure an explicit passing test:

```text
loss-sentinel
16,384 connect entry/exit pairs
              |
              v
     fixed 4 KiB ring + 1 s delayed drain
              |
              v
reservation_failures > 0 ---> terminal FAILED ---> qualification PASS

interrupted-inflight
released connect ---> /proc/PID/syscall == 42
              |
              v
       stop collector before syscall exit
              |
              v
entries=1, exits=0, pending=1 ---> terminal FAILED ---> qualification PASS
```

Neither sentinel is a clean-stream test. Loss passes only if workload truth records
all 16,384 completed operations, the kernel entry counter agrees with that attempt
count, at least one ring reservation fails, and terminal health is `failed`.
Interruption passes only if the executor directly observes the workload in the
frozen x86-64 connect syscall, the finalized stream reports at least one pending
socket operation, no workload-completion truth exists, and terminal health is
`failed`. A clean terminal record, an unobserved loss, a completed interrupted
workload, or a different syscall fails closed. Per-cell files and the two distinct
collector/object/workload identities are sealed before recursive campaign
publication. White Lion run `network-fault-qualification-v03-20261013-001` passed
both sentinels. The loss cell recorded all 16,384 entry/exit operations, submitted
and preserved 11 events, and explicitly accounted for 16,373 ring reservation
failures. The interruption cell preserved its syscall-42 snapshot and reported one
entry, zero exits, one pending operation, and zero emitted events. Both terminal
records were `failed`/`detected-incomplete`, as required, while both independent
qualification results were `pass` with empty failure lists. The recursive campaign
manifest digest is
`1140ffccaee5f2d62ec33414f32b23448e26d3a89c2b29bd4bae52eb960f8eda`;
the remotely and locally verified preservation-manifest digest is
`49ad76855e779d94dab8076326cefcc5a352d198eda43f7c012387463c2a5c5c`.
This qualifies only these two frozen expected-failure cells, not general overload or
cancellation behavior and not the network channel as a whole.

The current evidence flow is intentionally two-sided:

```text
trusted workload                         trusted sensor
      |                                       |
      v                                       v
canonical workload truth              canonical raw stream
      |                                       |
      +---------------+-----------------------+
                      |
                      v
          independent exact validator
                      |
          +-----------+------------+
          |                        |
          v                        v
       pass                    explicit failure
                         (including unmapped profile)
```

The validator does not treat a clean terminal health record as sufficient. The
independent truth and sensor observations must agree exactly on their semantic
identity fields, and the truth must independently satisfy the selected profile. For
example, the descriptor-reuse profile requires distinct socket cookies sharing at
least one descriptor, while the no-answer DNS profile requires successful resolver
outcomes with empty answer sets.

Two claims require more than the event/truth tuples alone. They are represented by a
canonical topology record, which the validator requires and the executor must seal:

- `descendant-scope` needs sealed evidence that the non-target cgroup is actually a
  descendant of the configured target; and
- `apptainer-network-namespace` needs a sealed, host-verified contained subject
  binding plus host and contained namespace identities proving separation.

The validator checks those facts against the sensor context and workload truth. The
frozen descendant, outside-sibling, and Apptainer-isolated topology cells are
platform-qualified only for their recorded White Lion boundaries; no broader
topology claim follows.

## Canonical operation normalization boundary

The network semantic stream now has a local canonical normalization boundary. It
maps every clean socket event to one `ambit.operation/v0.2` socket operation and
every clean name-resolution event to one `network.resolve` operation. Socket,
endpoint, name, and resolved-address identities are content-derived. The initiator
remains a trace-local task observation plus a weak `(boot ID, TGID)` process join
key; normalization never claims a process vertex or strengthens that join.

```mermaid
sequenceDiagram
    participant S as Digest-bound network JSONL
    participant V as Strict stream validator
    participant N as network-service-normalizer v0.1
    participant O as Canonical operations JSONL
    participant M as Derived manifest
    S->>V: bytes + expected SHA-256
    V->>V: require context, started health, events, clean stopped health
    V->>N: validated immutable records
    N->>O: one operation per event with source sequence and raw locator
    N->>M: bind source digest, output digest, counts, producer version
```

The materializer refuses symlinked or changing source files, requires the declared
source SHA-256, writes through a private partial directory, and publishes with one
rename. A clean zero-event stream becomes a collected-empty operation file. Failed
or lossy terminal health is rejected. The JSONL codec is strict, canonical,
write-once, and recomputes every record identity while decoding.

## Conservative process binding boundary

The local binding layer consumes the sealed normalized operation package, the v0.3
identity-derivation package, and the exact process JSONL stream named by the
derivation manifest. It validates all digest and size bindings, canonical manifests,
run identity, boot identity, strong process candidates, confirmed task membership,
and operation-time lifetimes before emitting one accounted result per operation.

```mermaid
flowchart LR
    N[Network normalization package] --> V{Source-bound verification}
    P[Process derivation v0.3] --> V
    R[Exact process JSONL] --> V
    V -->|unique process + confirmed live task| TP[confirmed-task-and-process]
    V -->|unique process, task not provable| PO[confirmed-process-only]
    V -->|no strong live process| U[unresolved-process]
    V -->|multiple strong live processes| A[ambiguous-process]
    TP --> S[Canonical binding set + report + manifest]
    PO --> S
    U --> S
    A --> S
```

The binding layer deliberately does not use socket cookies, endpoints, network
namespaces, UID/GID, command names, paths, or timestamp proximity to strengthen a
process identity. A process-group lifetime is not ended merely because its leader
task exits. Clean collected-empty operation streams produce an explicit empty set;
unresolved and ambiguous operations remain present rather than being discarded.

## Network graph projection boundary

The graph projection converts each bound operation into one assertion and reuses
content-derived resource vertices within the run. A socket cookie identifies a
boot- and network-namespace-scoped socket vertex; it never identifies a process.
Endpoint vertices retain their namespace and local/remote role. DNS names and
resolved addresses remain separate resource kinds, and answer ordering stays on the
assertion rather than being inferred from vertex ordering.

```mermaid
classDiagram
    class NetworkOperationAssertion {
      operation_record_id
      operation + outcome + result_code
      binding_status
      process_vertex_id?
      task_vertex_id?
      candidate_process_vertex_ids
    }
    class SocketVertex {
      boot_id
      network_namespace_inode
      socket_cookie
    }
    class EndpointVertex {
      family + transport
      address + port
      unix_address_type
    }
    class NameVertex {
      query_name
    }
    class AddressVertex {
      family + address
    }
    NetworkOperationAssertion --> SocketVertex : socket operation
    NetworkOperationAssertion --> EndpointVertex : local / remote
    NetworkOperationAssertion --> NameVertex : DNS query
    NetworkOperationAssertion --> AddressVertex : ordered DNS answers
```

The source-bound graph run accepts only an operation package and binding package
whose manifests form the exact digest chain. It checks one-to-one operation
accounting and exact resource support before atomically publishing the graph,
projection report, and manifest. A collected-empty source remains an explicit empty
projection.

## Production channel finalization boundary

The portable production finalizer now combines exactly three independently
accounted native producers into one `network-service` channel:

```mermaid
flowchart LR
    A[Socket lifecycle + transfer<br/>bind/listen/accept/send/receive] --> D
    B[Socket connect + shutdown] --> D
    C[DNS query + response] --> D
    M[Exact native capture manifest<br/>digest + size for every input] --> D
    D[Production network finalizer<br/>role checks, decode, merge, loss aggregation]
    D --> J[Canonical network.jsonl]
    D --> O[SensorChannelOutcome<br/>network-service]
    D --> P[Self-contained sealed package<br/>native evidence + report + manifest]
```

The three roles are required exactly once. A component may emit only the operations
owned by its role, exact duplicate native events are rejected, and records are
merged deterministically by boot time, role, and source sequence before receiving a
new channel-wide sequence. Terminal counters are summed rather than hidden. Any
component failure produces a failed channel outcome while retaining all available
native and canonical evidence; it cannot become a clean or empty channel.

`ambit-finalize-network-channel-v01` accepts only absolute source and destination
paths. It rejects symlinks, non-regular inputs, incomplete or noncanonical source
manifests, digest or size disagreement, unsafe directory chains, and an existing
destination. Publication uses a private temporary directory and one atomic rename.
The resulting package contains the exact source bytes, source manifest, canonical
stream, common channel outcome, finalization report, and package manifest.

The production runtime layer is now locally implemented behind a narrow Linux
system boundary. It independently re-reads the target cgroup identity, verifies the
frozen DNS subject against stable `/proc` process, credential, cgroup, namespace,
command, and start-time evidence, starts all three role-specific collector/object
pairs, and returns control only after all three readiness gates pass. Stop is
two-phase: every collector receives its stop request before any bounded wait, so one
slow drain cannot leave another producer running. Exit 0 and the producers'
evidence-bearing exit 1 are retained for semantic finalization; any other exit,
startup error, readiness error, timeout, or missing artifact publishes a separate
failed-runtime manifest and cannot be accepted as a native capture.

```mermaid
sequenceDiagram
    participant R as Trusted network runtime
    participant L as Lifecycle/transfer producer
    participant C as Connect/shutdown producer
    participant D as DNS producer
    participant W as Common workload gate
    R->>L: start exact admitted binary + object
    R->>C: start exact admitted binary + object
    R->>D: start with independently verified subject
    L-->>R: ready
    C-->>R: ready
    D-->>R: ready
    R-->>W: all-ready session (release may proceed)
    W-->>R: workload terminal
    par stop requests
        R->>L: SIGTERM
        R->>C: SIGTERM
        R->>D: SIGTERM
    end
    R->>R: bounded waits, drain, exact artifact check
    R->>R: manifest-last atomic publication
```

The reproducible combined native build script compiles the qualified
lifecycle/transfer, connect/shutdown, and DNS producer pairs plus the cgroup identity
helper and a static controlled DNS/TCP workload, and binds the complete Python
runtime/finalizer/qualification source set. The clean-cell executor starts the three
producers behind the all-ready gate, releases one exact-cgroup workload, serves one
fixed DNS answer and one TCP listener, then independently requires exactly five
truth-bound events: DNS send, DNS receive, connect, shutdown, and name resolution.
It compares cgroup, process, credential, namespace, socket-cookie, endpoint,
byte-count, and DNS-answer identity. Success is manifest-last and atomic; failures
remain under one deterministic `.partial` path with an explicit failure record and
cannot be mistaken for a qualified package. White Lion build
`network-channel-production-wl-20261014-001` subsequently established the G4
artifact boundary. The first clean-cell attempt correctly retained a failure rather
than publishing success, but exposed a packaging defect: its recursive manifest
builder rejected ordinary package directories along with unsafe entries. The
builder now skips real directories while continuing to reject symlinks and every
non-regular, non-directory entry; its independent verifier already enforced this
same distinction. At that checkpoint, a fresh build and clean-cell run were required
before G5 could be claimed. The next run produced a clean five-event semantic result and zero-loss
channel outcome, but the independent verifier correctly rejected its qualification
provenance: the producer had recorded the executable digest in `workload_sha256`,
while the frozen v0.1 verifier and fixtures define that field as the digest of the
sealed workload-truth payload. The producer now uses the established meaning, while
the executable remains separately bound by build provenance and the trusted
launcher. Verifier diagnostics now identify every disagreeing provenance field. Run
`network-channel-production-qualification-20261014-002` remains rejected evidence;
build/run `003` later supplied the required fresh boundary. The current admitted runtime is also
deliberately fail-closed to exact cgroup scope and one pre-verified DNS subject and
server port, matching the qualified DNS evidence. Descendant-wide DNS attribution
and broader resolver topology remain unsupported rather than inferred.

Build `network-channel-production-wl-20261014-003` and clean run
`network-channel-production-qualification-20261014-003` supersede the rejected
attempts without rewriting them. Independent replay accepted exactly five events,
zero loss, and manifest identity
`62e04ae8732adf81d07fb68866c23363f35f1d254b1b88c786c1ec1ae7386b98`.
Lifecycle campaign `network-channel-lifecycle-qualification-20261014-001` accepted
all four declared failure cells with campaign manifest identity
`c12ebfa2dcc2b4953c41876d57bf694d922cd62f1e4c0060e96ee1846521747c`.
Both campaigns were separately archived and passed remote plus transferred-local
verification. Therefore G1–G7 are closed for this exact White Lion configuration.
No pilot harness is part of this interface, and no descendant-wide DNS or general
resolver-topology claim follows.

The production lifecycle failure campaign is now also implemented locally. Four
strict static fixtures drive the real coordinator through exit-before-readiness,
readiness timeout, shutdown timeout, and invalid-exit paths. They run beside the
unmodified companion producers against an independently established exact-cgroup
subject. Acceptance is based on the coordinator's retained runtime-failure package,
not the thrown exception: an independent verifier requires the exact failure code,
role, diagnostic class, run binding, complete file set, and every digest and size.
Readiness cleanup failure has its own failure code and cannot pass a declared
readiness-only cell; shutdown-timeout evidence must name the lifecycle/transfer
producer. The campaign binds a conservative ten-second producer-readiness bound and
a separate two-second shutdown bound into both cell and campaign provenance.
After recursive sealing, a campaign-level verifier additionally requires exactly
the four declared scenario directories, complete outer checksum coverage, matching
cell manifests/results/provenance, and replayed runtime-failure semantics. A
separate no-replace preservation launcher reruns the clean or lifecycle verifier
before creating and sealing a readable archive. Its portable verifier validates the
outer manifest and provenance, rejects unsafe tar members, checks the embedded
source-manifest identity, and streams every archived source artifact through
SHA-256 without extracting it.

The first clean-campaign preservation attempt correctly stopped before publication
because its launcher emitted bare checksum names while the portable verifier
requires canonical `./`-prefixed names. The launcher now hashes explicit `./archive`
and `./provenance.txt` paths, matching both the source-evidence checksum convention
and the parser's safe relative-name contract. The failed `.partial` preservation is
retained and is not evidence; preservation must use a fresh destination.

```mermaid
flowchart LR
    S[Exact-cgroup subject] --> R[Production network runtime]
    F[One digest-gated fault fixture] --> R
    C[Unmodified companion producers] --> R
    R --> X{Declared lifecycle failure}
    X --> E[Immutable runtime-failure package]
    E --> V[Independent scenario + manifest verifier]
    V --> Q[Sealed four-cell campaign]
```

These executables exist only to qualify failure handling and are never admitted as
production producers. Their four-cell campaign and preservation package passed on
White Lion as recorded above. The production binding consequently hashes the real
producer set separately from the lifecycle fixtures and validators.

## Source-bound production admission

The `ambit.network-channel-qualification-source/v0.1` record requires four mutually
consistent inputs: independently replayed clean evidence, the independently replayed
four-cell lifecycle campaign, the clean preservation package, and the lifecycle
preservation package. It also binds the clean build provenance and runtime-source
manifest. Six native artifacts must match their exact build-provenance fields, and
every Python finalizer, decoder, codec, coordinator, semantic validator, campaign
verifier, and preservation verifier must match its exact sealed source-manifest
entry.

```mermaid
flowchart LR
    C[Clean five-event package] --> B[Network qualification binding]
    L[Four lifecycle-failure cells] --> B
    CP[Verified clean archive] --> B
    LP[Verified lifecycle archive] --> B
    I[Native build + runtime sources] --> B
    V[Independent validators] --> B
    B --> A[Reverified network-service channel plan]
```

Publication is manifest-last, write-once, and atomic. The bundle adapter requires
the exact six-file package, canonical configuration, complete role sets, matching
content hashes, v0.2 raw schema, qualified status, and no failure codes. This closes
the portable G8 admission implementation; White Lion materialization and a complete
production bundle run remain the next platform gates.

White Lion binding `network-channel-binding-20261014-001` subsequently materialized
this package and reverified every member. Its outer `SHA256SUMS` identity is
`43dc46e99a0fb15bc19e67f3f09ee40714a78d00c21853ad824571c5324dc58c`;
the bound configuration, implementation, source-evidence, and validator identities
are `8e1c30f6…`, `932ce0c4…`, `a8ba3bf9…`, and `db496bd2…`. A separate read-only CLI
now exercises the bundle adapter against an existing package, so compatibility
admission is independently replayable without invoking the write path. The next
claim requires a joint production process/network collection; the clean
qualification package cannot supply process identity and must not be repurposed as
process-binding evidence.

The trusted launcher also invokes a separate read-only verifier after recursive
sealing. It requires complete digest-and-size coverage, optionally checks the outer
`SHA256SUMS`, rebuilds the canonical stream from the three native raw/terminal
producer pairs, replays the independent workload comparison, checks the common
channel outcome, and verifies provenance links to the native and finalized package
manifests. Producer output alone is therefore insufficient to qualify the cell.

## Pilot job graph v0.3 composition boundary

The v0.3 composer adds network operations to the pilot graph without changing the
already qualified filesystem-only v0.2 format. It embeds each verified view intact,
then creates a shared process-endpoint table only for confirmed process identities.
The table is a join index, not new observational evidence.

```mermaid
flowchart LR
    S[Sealed structural graph] --> V{Verify manifests, reports,\ndigests, run identity}
    F[Sealed filesystem projection] --> V
    N[Sealed network projection] --> V
    V --> C[Compose v0.3 without rewriting assertions]
    C --> P[Deduplicated confirmed\nprocess endpoint mappings]
    C --> U[Unresolved and ambiguous\nassertions retained in channel views]
    P --> O[Graph + complete accounting report + manifest]
    U --> O
```

Every confirmed filesystem or network process endpoint must match the canonical
identity of a structural process vertex. A process shared by both channels appears
once in the endpoint table. Candidate processes on ambiguous assertions are not
promoted. Publication accounts for every structural vertex and relationship, both
channels' resources and assertions, and every confirmed endpoint mapping before a
single directory rename.

These are implemented portable transformation boundaries, not a platform-qualified
network channel. Production collector admission, a sealed White Lion derived-chain
and v0.3 composition replay, bundle integration, remaining frozen qualification
cells, and channel-level acceptance remain required.

[Back to documentation index](README.md)
