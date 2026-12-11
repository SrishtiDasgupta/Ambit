# White Lion campaign placement

Slurm assigns `user_srishti` to the dedicated `ambit` partition on White Lion nodes 1–4. The user's only Slurm association is `ambit-campaign/ambit` with UID 39200065, QoS `normal`, a three-running-job limit and a 30-minute allocation limit. The site-wide default remains `batch`. [Effective controller configuration](final.txt) · [Machine-readable policy](policy.json) · [Before and after hashes on all 19 hosts](slurm-conf-hashes.json)

Slurm had one partition-independent association for the user under account `default`. It refused to delete that association while it was the default account. The migration made `ambit-campaign` the default and removed both old associations. `AccountingStorageEnforce=associations,limits,qos` remains active. A UID-specific controller hook supplies `ambit` when the user omits a partition. Because `EnforcePartLimits=NO`, the same hook rejects explicit required nodes outside 1–4 at submission time. [Accounting migration](associations.log.gz) · [Installed hook](../../../../deploy/ansible/files/isc_ambit_partition/job_submit.lua) · [Slurm job submission API](https://slurm.schedmd.com/job_submit_plugins.html)

| Control | Result |
| --- | --- |
| Plain `sbatch` with no partition variable or option | Job 16748 completed on node1 in `ambit` and inherited the 30-minute limit. |
| `sbatch -p batch` | Rejected at submission with an invalid account/partition combination. |
| `sbatch --nodelist=white-lion-node5` | Rejected at submission by the required-node check. |
| In-job plain `sbatch` | Parent 16749 ran on node2 and submitted child 16750. The child completed on node1 in `ambit`. |
| `sbatch -p ambit,batch --nodelist=white-lion-node5` | Rejected at submission by the required-node check. |

The initial node5 probe was deliberately held. Slurm accepted it before the required-node check was active. Job 16747 was cancelled while held with no allocation. The retained controls distinguish this attempt from the successful verification. [Final control receipts](controls.json) · [Initial attempt](controls-initial.json)

The playbooks implement a White Lion site overlay. FlexCluster's generic scheduler and identity provisioning can replace the overlay or recreate the unpartitioned association. The verification applies to the recorded configuration. No capture changes or rehearsal trials were made during these checks. [Configuration playbook](../../../../deploy/ansible/isc_ambit_partition.yml) · [Association migration](../../../../deploy/ansible/isc_ambit_partition_assoc.yml)
