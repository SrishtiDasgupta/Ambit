# E2b platform comparison with F2

| Host | F2 kernel | F2 kernel and BTF witness | E2b kernel | BTF comparison | Native BPF objects | Slurm config | Nova placement group |
| --- | --- | --- | --- | --- | --- | --- | --- |
| white-lion-login | 5.15.0-203-generic | F2 canary `isc-transit-f10`, controller session | 5.15.0-203-generic | Same | Same | Changed | 1 |
| white-lion-node1 | 5.15.0-204-generic | F2 canary `isc-transit-f10`, job 15614 | 5.15.0-208-generic | Same | Same | Changed | 2 |
| white-lion-node2 | 5.15.0-204-generic | F2 canary `isc-transit-f10`, job 15616 | 5.15.0-208-generic | Same | Same | Changed | 1 |
| white-lion-node3 | 5.15.0-204-generic | F2 canary `isc-transit-f10`, job 15617 | 5.15.0-208-generic | Same | Same | Changed | 1 |
| white-lion-node4 | 5.15.0-204-generic | Accepted S1-01 archive, job 15547 | 5.15.0-208-generic | Same | Same | Changed | 1 |
| white-lion-node5 | Unavailable | Outside the F2 canary and scenario allocations | 5.15.0-208-generic | Unavailable | Same | Changed | 1 |

The F2 kernel and BTF values come from the filesystem collector's `replay/filesystem/context.jsonl`. The frozen fingerprint records the canary context hashes for login and nodes 1–3. Node4 hosted the out-of-scope canary control, so the frozen fingerprint has null F2 entries for that host. The accepted S1-01 archive supplies the node4 values in this table and its context hash is recorded separately. [F2 canary report](../../stage_f2/qualification.json) · [Node4 archive witness](qualification/node4-f2-baseline.json)

The offline audit verified 125 archive hashes from the F2 attempt ledger and 185 filesystem context hashes against the archives' own manifests. All 25 accepted scenario slots used `5.15.0-204-generic` on worker nodes 1–4 and `5.15.0-203-generic` on login. Twenty slots from S1, S2, S2b and S4 were carried forward after offline admission replay. The five S3 slots were run live under F2. [F2 attempt ledger](../../stage_f2/attempts.json) · [F2 scenario runs](../../stage_f2/runs.json)

The collector records the running release from `uname` and independently hashes the bytes of `/sys/kernel/btf/vmlinux`. The latter file contains kernel type metadata. On workers 1–4 its SHA-256 is `e386c145d82b170e28ba39fb1ae54e65f45245dc989a80f72810ddf054718cf7` under both reported releases. This identifies the BTF blob only. The kernel images, code paths and runtime performance are outside that hash, and the retained records do not identify which package changes left the BTF bytes identical. [Collector platform identity](../../../../src/ambit/filesystem_channel_runtime_linux.py) · [E2b fingerprint reader](../../../../src/ambit/isc_e2b_fingerprint.py)

The fingerprint covers login and the five workers eligible for the frozen benchmark routes. It includes the complete installed Debian package inventory on each host. The F2 freeze did not retain an equivalent inventory. The observed BPF object hashes match F2 in both source selections. Slurm configuration changed on the benchmark hosts and retains the effective Contain flag.

E1 jobs 15638–15642 passed independent native binding checks. The S3 chain 15634 → 15636 → 15637 passed with the outside control 15635 flagged. The current-boot S1-01 rerun passed as job 15643 inclusive of all 15 frozen score and label pairs.

See [platform fingerprint](platform-fingerprint.json) and [qualification receipts](qualification/).
