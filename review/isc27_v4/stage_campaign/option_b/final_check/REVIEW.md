# Account isolation and public-input Q1 review

The user's original checkout is in `/nfshome/ambit-old-trials-20261211/user_srishti-working-checkout`. Its root owner and mode are 0 and 0700. The archive preserved directory inode 6719106, the Git directory, uncommitted content and internal ownership. Root saved the directory's previous UID, GID and mode outside the account. The already reviewed workstation source at 95475e6f supplied a separate deployment at `/nfshome/ambit-operator-95475e6f`. Ansible runs the site provisioning operations there as root. The root deployment verified the installed reader hashes. The measured agent retains its workload UID and capped slice. The first worker probes immediately after the rename still saw the old NFS path. Subsequent independent probes on all five machines found it inaccessible. [Move](archive.log) · [Ownership and root provisioner invocation](ownership.log) · [Five access probes](access.log) · [Installed reader](reader-final.log)

## Inventory results

**The five hosts passed the isolation probes.** A fresh readable-file inventory used the account's UID and groups on each host. The audit compared 1,289 private-study/source digests and checked names. Its first pass identified separately installed copies, including renamed source files. The operator restricted verified copies, then repeated the inventories. The post-remediation scans below had zero matching files, zero hash-check errors and zero persistent enumeration errors.

| Host | Entries in final host inventory | Initial loose-source matches | Final matches | Packaged-source matches before / after restriction |
|---|---:|---:|---:|---:|
| Login | 480,011 | 965 | 0 | 664 / 0 |
| Node 1 | 453,648 | 43 | 0 | 518 / 0 |
| Node 2 | 452,879 | 26 | 0 | 502 / 0 |
| Node 3 | 448,753 | 5 | 0 | 377 / 0 |
| Node 4 | 451,381 | 40 | 0 | 478 / 0 |

The packaged-source audit opened readable ZIP, Python and tar distributions as the workload UID and inspected their member names. Dedicated user ACLs blocked every positive package. The final package probe rechecked effective access to every match. No package read errors were reported. Readable Slurm workflow images were inspected through their filesystem indexes. Login also had an idle historical pytest workspace with mock images, which was archived. Public Hermes and ordinary site software remain available; the protected harness here means the study's private orchestration and measurement code. The external read-only CVMFS catalogs retained the identical root hashes on all five hosts. These are point-in-time filesystem and package checks. The digests of the full private manifests accompany each host summary. [Package results](package-access.log) · [Worker images](images.log) · [Login image](images-login.log) · [Final login inventory](final-white-lion-login.summary.json) · [Final worker inventory example](final-white-lion-node1.summary.json)

Per-file prior modes, ownership and ACLs are under root custody in `/nfshome/ambit-inventory-after-checkout-95475e6f`. The unredacted inventories are under `/nfshome/ambit-final-inventory-95475e6f`. The separate root operator distribution was built from `git archive 95475e6f src/ambit deploy/ansible review/isc27_v4/stage_campaign/option_b` and the verified reader update. Only operator-controlled source was deployed.

## Restoration after the campaign

With the workload account idle, invoke this command from the trusted operator workstation. The playbook verifies the archive inode and device and refuses to replace an existing destination. It restores the original directory ownership and mode from the private receipt, then renames it back. The restoration was reserved for after the campaign.

```sh
AMBIT_ANSIBLE_LIMIT=white-lion-login ./deploy/ansible/run_white_lion_ansible.sh review/isc27_v4/stage_campaign/option_b/final_check/restore.yml
```

[Restore playbook](restore.yml)

## Offline reader

Q1 takes the project location and original README digest from the provisioner's root-owned project record. The reader verifies the digest against the public workflow README. Its NOAA inventory includes all eight dates in the declared range, each with a local path and an archive URL. The GR4J inventory includes both published locations for the forcing. LAMMPS declares the trajectory input script. Directory contents, cohort, output values and job recipes do not determine the inventory. Missing evidence leaves the origin unknown. A readable URL or a connection to NOAA alone does not establish a download of a particular day's file. When the README assigns no rank, an input with no witnessed rank has one unknown unit. The historical layouts use the retained launch arguments and bind mounts for compatibility.

Job 16760 predates the new provisioner record. The replay supplied the original public GR4J declaration and used the Slurm snapshot's WorkDir as the project root. It normalized the sealed transport and Hermes receipts using the production reader. Only after unit construction did it compare Q1 with the independent worker marker and Q3 with the fixed dispatch. No recipe was supplied. The comparison with the earlier adapter checks the unit, view, label, value and outcome in all ten cells. The native worker read is event 2226 and the creating call is natural-submit. [Replay](replay_natural.py) · [Scores and witnesses](natural.json)

| Job 16760 | V1 | V2 | V3 | V4 | AMBIT |
|---|---|---|---|---|---|
| Q1, forcing source | Correct | Correct | Unknown | Correct | Correct |
| Q3, creating call | Correct | Unknown | Unknown | Correct | Correct |

The checked-in reader at the reviewed commit is the regression baseline. Across 25 scenarios all 800 historical view judgments matched and AMBIT reproduced **135 correct, 0 wrong and 25 unknown**. On the ten separate S3c runs every compared Q3 row matched. That committed release credits ten continuations. The separate local admission candidate returns unknown on all ten and scores 130 correct, zero wrong and 30 unknown on the main table. Its five additional unknowns are the main S3 continuation units. The two totals belong to different admission rules. [Local candidate replay](working-guard.log) · [Local input hashes](local-guard-inputs.json). The Q1 patch does not change submission admission. [35-run comparison](regression.json) · [Reader fingerprint](reader-freeze.json) · [Candidate S3c check](local-guard-check.log) · [Focused tests](tests.log)

## Reproduction

From a clean checkout of this revision, with the original retained historical inputs available locally, run the replay and tests with the repository Python 3.11 environment.

```sh
q=review/isc27_v4/stage_campaign/option_b/final_check
PYTHONPATH=. python3.11 "$q/replay_natural.py"
PYTHONPATH=. python3.11 "$q/regression.py"
python3.11 "$q/freeze_reader.py" .
```
