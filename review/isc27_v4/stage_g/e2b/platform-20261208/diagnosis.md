# E2b platform interruption on 8 December 2026

Job 15709, the fourth arm of LAMMPS OFF/OFF block 03, failed the node1 platform check before the scientific step. Slurm recorded a failed batch step and a completed extern step with no step `.0`. The failed arm retains its original assignment and fingerprint. The incomplete block stays in the ledger. [Attempt table](../attempts.json)

Node1's unattended APT service ran from 07:16:57 to 07:21:17 CET. The package transactions started at 07:17:10 and ended at 07:21:10 CET. They removed packages for the older 203 kernel and upgraded packages including Python 3.10, Expat and ncurses. The package inventory differs from the original E2b snapshot in 40 entries. Job 15709 started at 07:23:32 CET. The retained per-arm gate reported a combined fingerprint mismatch. The current comparison isolates the package inventory because node1's boot ID, running kernel release, BTF hash, native BPF and observer artifact hashes, and Slurm configuration hash all match the freeze.

| Benchmark host | Running kernel | Boot ID, BTF, BPF objects and Slurm config | Package entries changed | APT upgrade service in CET |
| --- | --- | --- | ---: | --- |
| Login | 5.15.0-203-generic | Match | 48 | 07:25:14–07:29:25 |
| Node 1 | 5.15.0-208-generic | Match | 40 | 07:16:57–07:21:17 |
| Node 2 | 5.15.0-208-generic | Match | 38 | 07:37:30–07:41:55 |
| Node 3 | 5.15.0-208-generic | Match | 5 | 07:42:37–07:43:22 |
| Node 4 | 5.15.0-208-generic | Match | 33 | 07:51:33–07:54:54 |
| Node 5 | 5.15.0-208-generic | Match | 0 | 07:30:36–07:30:41, no package transaction |

The per-host exports include APT history, the current and retained boot list, unattended-upgrade logs and the systemd unit journals from midnight Europe/Berlin. The journal and APT log timestamps are UTC. The [machine-readable comparison](comparison.json) includes the old and new values and every changed, removed or added package. [Login](white-lion-login.json.gz) · [Node 1](white-lion-node1.json.gz) · [Node 2](white-lion-node2.json.gz) · [Node 3](white-lion-node3.json.gz) · [Node 4](white-lion-node4.json.gz) · [Node 5](white-lion-node5.json.gz)

The two APT timers and unattended-upgrades service were verified inactive and disabled on all 19 hosts for the experiment period. Both APT service units were also inactive at verification. The first check on node10 saw an already-started download, which finished before the final check. The receipt preserves the previous states. [Unit-state receipt](automatic-update-units.json)

All 51 passed arms stay in their assigned blocks. The APT download service overlapped job windows for NOAA jobs 15682 and 15685. Node1's upgrade service overlapped completed LAMMPS job 15708, an OFF/OFF arm. These flags describe temporal overlap and do not estimate the effect of update activity. Final reporting keeps the two platform periods identifiable. The original fingerprints, calibration, order and statistical plan remain pinned. The dated fingerprint records the new package inventories and testbed settings for the 140 previously unstarted assignments, starting with `arm-b208-gr4j-cmp-03-1`. [Continuation fingerprint](../platform-fingerprint-resume.json) · [Continuation binding](../resume.json)
