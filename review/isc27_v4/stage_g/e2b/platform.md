# E2b platform comparison with F2

| Host | F2 kernel | E2b kernel | BTF comparison | Native BPF objects | Slurm config | Nova placement group |
| --- | --- | --- | --- | --- | --- | --- |
| white-lion-login | 5.15.0-203-generic | 5.15.0-203-generic | Same | Same | Changed | 1 |
| white-lion-node1 | 5.15.0-204-generic | 5.15.0-208-generic | Same | Same | Changed | 2 |
| white-lion-node2 | 5.15.0-204-generic | 5.15.0-208-generic | Same | Same | Changed | 1 |
| white-lion-node3 | 5.15.0-204-generic | 5.15.0-208-generic | Same | Same | Changed | 1 |
| white-lion-node4 | 5.15.0-204-generic | 5.15.0-208-generic | Same | Same | Changed | 1 |
| white-lion-node5 | Unavailable | 5.15.0-208-generic | Unavailable | Same | Changed | 1 |

The comparison covers login and the five workers eligible for the frozen benchmark routes. The fingerprint includes the complete installed Debian package inventory on each host. The F2 freeze did not retain an equivalent package inventory. Node4 uses the retained F2-accepted S1 archive as its historical BTF and kernel witness. Node5 lacks a retained F2 kernel and BTF witness.

The current workers run the same 208 kernel and BTF. Login remains on 203. The observed BPF object hashes match F2 in both source selections. Slurm configuration changed on the benchmark hosts and retains the effective Contain flag.

E1 jobs 15638–15642 passed independent native binding checks. The S3 chain 15634 → 15636 → 15637 passed with the outside control 15635 flagged. The current-boot S1-01 rerun passed as job 15643 inclusive of all 15 frozen score and label pairs.

See [platform fingerprint](platform-fingerprint.json) and [qualification receipts](qualification/).
