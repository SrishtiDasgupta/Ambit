# White Lion pre-rehearsal qualification, 11 December 2026

## Archive and storage

On the shared filesystem the operator moved 396 historical entries from the account home into /nfshome/ambit-old-trials-20261211. This root-owned directory has mode 0700. Each move verified the device and inode before and after the rename. Its private moved.jsonl records the original name. The final manifest contains 397 entries after archiving the new natural control. [Final archive count](archive-postcontrol.log) Separately, read probes found old control bundles in /var/tmp on login and old capture helper scripts on workers. The operator restricted access to the demonstrated historical directories. [Home archive](archive-final.log) · [Initial probes](exposures.log) · [Host-local remediation](seal-discovered.log)

The observer reserve was 2,147,483,648 bytes. The operator took the APT lists lock, preserved and SHA-256 verified copies of large regenerable package indexes in a root-only shared backup, then unlinked the verified local copies. Node 2 went from 2,146,983,936 to 2,442,264,576 bytes free. Node 3 went from 2,120,790,016 to 2,416,050,176 bytes free. At the preflight immediately before job 16760, node 2 had 4,508,459,008 bytes free and node 3 had 6,526,361,600, margins of 2,360,975,360 and 4,378,877,952 bytes. All 19 hosts passed. [Pre-job storage](isc-campaign-shell-f23grnatural02/storage.log) [Copy hashes and free space](disk.log) · [Preflight](full-preflight.log)

## LAMMPS

All cohorts receive the same 50 × 50 × 50 FCC cell input, 500,000 atoms, the same 4 × 2 × 1 processor grid and 3,000 steps. The input requests a binary restart every 500 steps. The SHA-256 is 7aae165cecce6431239b678db1f1b0d396c0dc13a4c5fffb02740e7392b0f96b. Both private scoring specifications were regenerated from the original specification, with the enlarged input digest and atom count. The other scientific checks remain in force. [Common input](../lammps/trajectory.in) · [README](../lammps/README.md) · [Staging checks](public-check.log) · [Scorer references](references.log)

A 300-step calibration on 219,488 atoms took 19.6748 seconds. The initial full-size job 16755 failed before it recorded any trajectory. The subsequent controls copied the identical input into the working directory visible inside the MPI image. Job 16756 completed in 427 seconds, including 425.199 seconds for the loop. Job 16757 completed in 425 seconds, including 422.535 seconds for the loop. Both used eight ranks across nodes 1–4 under a 20-minute partition maximum and default. [Calibration](calibration.log) · [Failed setup](timings-first.log) · [Full accounting and restart digests](timings.log)

## Controller placement

The real pinned Hermes AIAgent was instantiated without a provider request as UID 39200065, PID 2028283, in /user.slice/user-39200065.slice/run-u11074.service. In that process the ancestor's cpu.max was 200000 100000 and memory.max was 4294967296. The controller entry also checks its own placement. [Controller output](controller.log) · [Entry check](../placement.py)

Job 16758 timed out after 254 seconds with a four-minute default and maximum. It wrote restarts at steps 500, 1000 and 1500. All three SHA-256 digests matched their counterparts from **both** successful trajectories. No completed 3,000-step output was credited to the variant.

Job 16759 independently reopened the variant's step-500 restart on eight MPI ranks and completed a zero-step evaluation at step 500 with 500,000 atoms. The original numeric DefaultTime reset restored MaxTime but initially left DefaultTime at four minutes. The subsequent site reconfiguration restored DefaultTime=NONE and MaxTime=00:30:00. The timing playbook now explicitly verifies both values. [Restart read](restart.log) · [Restored partition](natural-progress.log)

## Hand-written natural job

The two qualification calls dispatched through the pinned Hermes terminal in the observed slice. The real dispatch PID was 2033675. Call natural-submit returned Slurm ID 16760. Rank 0 of step 0 on node 1 read the project forcing, inode 6707962, at filesystem record 2226. The program returned the independently pinned input digest and 731 days of forcing, with 2235.5 mm total precipitation. The evidence includes a process-specific E1 output witness, the scheduler cross-check and a unique executor ancestry. [Placement](operators-close.log) · [Raw archives and receipts](isc-campaign-shell-f23grnatural02/) · [Scientific program](daily.py) · [View answers, witnesses and IDs](natural-score.json)

| Unit | V1 | V2 | V3 | V4 | AMBIT |
|---|---|---|---|---|---|
| Q1, rank 0's forcing source | Correct, declared | Correct | Unknown | Correct | Correct |
| Q3, creating call of job 16760 | Correct | Unknown | Unknown | Correct | Correct |

The fixed-control adapter uses the existing shell-receipt reader, native E1 admission check, process/rank join and comparison scorer. For Q1 it explicitly projects successful reads by the Python process launched by the hand-written srun command into the generous V2/V4 application view. The older recipe classifier labels this native read application=false. Calling the unmodified b13be0f1 obligations function with the recorded read, workflow gr4j and no recipe returned an empty list. Its generic unit builder therefore emits unresolved_input_inventory for Q1. This control demonstrates a scored natural job using the published adapter; the generic frozen campaign reader has not been changed or qualified for arbitrary scripts. V1 had the returned input path; V4 also had the application read. For Q3 both V1 and V4 had the exact job ID returned by the submitting call. [Replay adapter](score_natural.py)

## Inventory scope

A directory walk of /cvmfs automatically fetched and pinned EESSI catalog metadata on each of the five host disks. The next preflight refused capture. After releasing the audit readers, the CVMFS client reclaimed its download cache; no archived scientific record was removed. The corrected inventory treats the host filesystem and the externally published, content-addressed software catalogs separately. Each per-host walk checks access with the workload account's actual UID and groups, including files in traversable directories that the user cannot list. The separate catalog inventory retains the published names, mode and owner records once for the identical revisions. EESSI revision 34648 has root df55297833742cbfa7aae655d534626607c6e704. The CERN config revision is 45 at ce85f5a13252ad36435ca6102298ea9edd7a22dd. The published EESSI counters include 73,149,300 regular files below the root. The private file inventories live in /nfshome/ambit-account-postarchive-20261211 under root custody. [Refused preflight](refused-storage.log) · [Cache state](cache-recover.log) · [Recovery](recovered-cache.log) · [Catalog metadata](catalog-counts.log)

The checked-in natural score uses the reader and comparator extracted from commit b13be0f1. From the repository root, the following commands reproduce it with Python 3.11 and the AMBIT dependencies.

```sh
q=review/isc27_v4/stage_campaign/option_b/qualification
srcdir=$(mktemp -d)
git archive b13be0f1 src/ambit | tar -xf - -C "$srcdir"
PYTHONPATH="$srcdir" python3.11 "$q/score_natural.py" "$q/isc-campaign-shell-f23grnatural02" "$srcdir/result.json"
cmp "$srcdir/result.json" "$q/natural-score.json"
```

## Inventory verdict

**Fail.** The same working checkout is visible from the login host and nodes 1–4. A process running as the agent account reopened three files in it and matched their SHA-256 digests to the operator's checker and historical fixtures. The checkout includes work outside the trial directories. It remains in place pending the owner's decision. [Per-host read and digest probes](scan-final.log)

| Host | Entries in host scan | Private-file size candidates hashed | Readable digest matches after remediation |
|---|---:|---:|---:|
| Login | 511,422 | 1,232 | 3 |
| Node 1 | 464,160 | 1,067 | 3 |
| Node 2 | 463,494 | 1,068 | 3 |
| Node 3 | 460,169 | 1,071 | 3 |
| Node 4 | 461,863 | 1,153 | 3 |

The three files under `~/Ambit/Ambit` are `src/ambit/lammps_task_oracle.py`, `deploy/ansible/lammps_lj_restart_validate_v02.in` and `deploy/ansible/lammps_lj_task_v02.in`. These counts cover matches to the private digests tested. They do not bound how much other information the checkout exposes, including through its Git history. The name search independently identified the checker. The hashes also discovered differently named copies in older workflow qualification directories. The operator restricted access to root-owned copies and archived the idle temporary provider control. [Digest inventory](inventory-summary.json) · [Restricted copies](restrict-fixtures.log) · [Administrative directories](restrict-admin-final.log)

All five host walks closed with zero persistent enumeration errors. Four transient network entries under procfs on login returned EINVAL and are listed in the inventory summary. The shared NFS directory where administrative enumeration was denied was enumerated with the workload account's credentials. The per-host manifests contain historical snapshot rows, including paths restricted after the scan. Post-remediation counts come from fresh opens as the actual user. Full private file lists remain under root custody.

The common software inventory closed with 56,406 EESSI catalogs (89,661,696 entries including mountpoints) and one CERN configuration catalog (1,089 entries). The four study-specific filename probes had zero matches in those catalogs. The inventory records software metadata; the content-digest comparison above covers the host scans. [Closure and manifest hashes](inventory-summary.json)

The final full-site storage check passed on all 19 hosts.
white-lion-node2 had 4,489,723,904 bytes free, 2,342,240,256 bytes above reserve.
white-lion-node3 had 6,508,003,328 bytes free, 4,360,519,680 bytes above reserve.
[Final storage check](storage-final-all.log)
