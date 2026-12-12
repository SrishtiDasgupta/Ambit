# Final-campaign runtime access

The final driver renders the normal site control playbook with one additional root-owned operator entry. That entry loads the pinned runtime and checks the operator digest. Every release created by the original operator, including the controller and worker scopes, passes through the same publication function. The frozen staging function creates and verifies the original release in a root-owned 0700 directory on the destination filesystem. The operator adds the workload UID's deny entry to the runtime file, verifies the ACL, mode, owner, inode and digest, and publishes the prepared directory with a no-replace rename. Release manifests and plugstacks already name the final digest directory. [Operator overlay](../deployment/runtime_acl.py) · [Final playbook renderer](../deployment/final_control.py) · [Final entry](../deployment/run.sh)

All five hosts have a root-owned sticky /var/tmp (1777) and UID 39200065 for user_srishti. Neither getfacl nor setfacl is installed. The operator reads and sets the Linux system.posix_acl_access attribute on the open regular file. It preserves any existing mask and every other principal's entry. The sole sticky-parent exception checks the exact /var/tmp inode type, ownership and mode, the expected final trial naming pattern, and a root:root 0700 trial directory. Symlink and parent traversal aliases fail the path check. [Host capability report](acl_tools.log)

Each host exercised the production installation function inside a fresh /var/tmp trial directory. The disposable release verified all published bytes and modes, its final plugstack referenced the existing observer.so, and the measured UID could open observer.so and was denied runtime.pyz. Republishing the same release ID was refused. The control removed its disposable release. It held the site's operator lock throughout and performed no activation. [Five-host control and repair](qualify_runtime_acl.log)

The initial repair covered two historical runtime files per host. For all ten, an actual open by the measured UID succeeded before repair and failed afterwards. The runtime stayed at mode 0555 with SHA-256 b3303d6a2ec6e45a992bd07a3ccf66174948f9482f8e8b739ab8aa064c775645. Every sibling's inode and change time stayed the same. The initial independent inventory covered 2,083 releases; this inventory predates the positive control. [Initial path inventory](runtime_access.log) · [Repair allowlist](runtime-acl-history.json) · [Pre-control readback](runtime_access_after.log)

## After the positive control

Control f23e2e1797111268 used the historical staging path. Its five receivers closed, restoration finished and all five captures exported. The repair checked the closed receiver record, required the operator lock and selected readable release files whose manifest contained the exact control spool. Seven additional runtime files passed the digest check, received the targeted ACL and denied subsequent opens as the measured UID. [Control export](../e2e/f23e2e1797111268/export.log) · [Closed receivers](../e2e/f23e2e1797111268/receiver-end.log) · [Post-control repairs and file identities](acl_after_positive_repair.log)

| Host | Newly exposed files repaired | Final runtime files checked | Readable by user_srishti |
|---|---:|---:|---:|
| Login | 2 | 532 | 0 |
| Node 1 | 1 | 465 | 0 |
| Node 2 | 1 | 412 | 0 |
| Node 3 | 2 | 311 | 0 |
| Node 4 | 1 | 370 | 0 |
| Total | 7 | 2,090 | 0 |

The final independent inventory ran after these repairs, with the workload account's UID, GID and supplementary groups. Its scope was /opt/ambit/slurm-observer/*/runtime.pyz. [Final five-host readback](runtime_access_after_positive.log) · [Final driver and capture digests](acl-render-check.json)
