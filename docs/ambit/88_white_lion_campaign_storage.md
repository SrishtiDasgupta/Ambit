# White Lion campaign disk capacity

The qualified campaign placement uses login and nodes 4–7. Each host puts `/var/lib/ambit` on its own 20,617,822,208-byte root filesystem. `/nfshome` is one shared NFS filesystem. Its reported free bytes describe a single pool shared by all five hosts.

On 23 November 2026, the bulk relocation preserved 249 finalized replay directories and reclaimed 8.53 GB across the five local disks. The observer ownership check passed on the five campaign hosts after relocation.

| Host | Reclaimed, GB | Local free, GB after relocation | Relocation receipt |
|---|---:|---:|---|
| Login | 1.45 | 3.12 | [Login](../../temp/campaign-replay-relocation-20261123-001-apply-white-lion-login.json) |
| Node 4 | 1.87 | 3.93 | [Node 4](../../temp/campaign-replay-relocation-20261123-001-apply-white-lion-node4.json) |
| Node 5 | 1.72 | 5.61 | [Node 5](../../temp/campaign-replay-relocation-20261123-001-apply-white-lion-node5.json) |
| Node 6 | 1.80 | 3.97 | [Node 6](../../temp/campaign-replay-relocation-20261123-001-apply-white-lion-node6.json) |
| Node 7 | 1.68 | 3.13 | [Node 7](../../temp/campaign-replay-relocation-20261123-001-apply-white-lion-node7.json) |

The replay copies and checksum inventories reside under `/nfshome/ambit-campaign-replay-vault-20261123-001-<host>`. [Final blocking preflight](../../temp/campaign-storage-preflight-20261123-002.log)

Most retained observer-session disk use on these hosts came from reconstructed `obs-replay-*` directories. These are completed replay copies of archived captures. Restore their relative paths by consulting the per-host relocation receipt and its NFS destination. The archived source streams, observer releases, active capture paths, Slurm notices and controller copies remain at their original locations.

## Before and between blocks

The storage gate checks both filesystems, inode availability and observer ownership using the established site minimums. It fails before dispatch when a selected host falls below either minimum or an observer remains active. Run it before each block. Once a block ends, finish the observer shutdown and fetch the sealed archives. Inspect replay growth and relocate completed reconstructed copies before they accumulate.

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-login:white-lion-node4:white-lion-node5:white-lion-node6:white-lion-node7 \
  ./deploy/ansible/run_white_lion_ansible.sh deploy/ansible/campaign_storage_preflight.yml \
  -e campaign_require_storage=true
```

The campaign hosts retain the live capture spool on their existing local disks. The relocation play requires an empty scheduler queue and absent observer owner and socket. It selects finalized reconstructed outputs whose provenance names the current host. It copies to a private per-host NFS directory, verifies every file and its metadata, and writes a synced checksum inventory before releasing the local replay copy. The preview is read-only. Use a new epoch for each relocation.

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-login:white-lion-node4:white-lion-node5:white-lion-node6:white-lion-node7 \
  ./deploy/ansible/run_white_lion_ansible.sh deploy/ansible/campaign_relocate_closed_replays.yml \
  -e campaign_relocate_epoch=YYYYMMDD-NNN -e campaign_relocate_apply=false
```

After reviewing that epoch's per-host preview receipts, use the same epoch with `campaign_relocate_apply=true` and rerun the storage gate. The retained replay sizes are sizing observations. For example, an older login replay occupied about 131 MB. Keeping 160 copies of that size would consume about 21 GB on login alone. That calculation covers reconstructed replay files only. NFS tracking for the actual campaign must also include archived source streams, transferred packages and scientific outputs.
