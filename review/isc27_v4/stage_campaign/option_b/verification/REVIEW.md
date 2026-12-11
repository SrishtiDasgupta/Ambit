# White Lion pre-qualification review, 11 December 2026

**Hold rehearsal 2.** Three operator-written software checks ran. Qualification of the end-to-end reader and the account's readable namespace is open.

| Slurm job | Outcome |
|---|---|
| 16751 | Batch failed before launching MPI. The module profile had not yet been installed. [Log](batch-first.log) |
| 16752 | The 8-rank step completed all 3,000 steps. Its loop took 19.7618 seconds. Python was unavailable in the subsequent step during deployment. [Log](batch-16752.log) |
| 16753 | Completed in 22 seconds with exit 0. MPI step 0 ran on nodes 1–4 with eight ranks. LAMMPS reported 17.8871 seconds, 256 atoms and 3,000 steps. Step 1 imported NumPy 1.26.4, netCDF4 1.7.2, xarray 2024.7.0 and the site GR4J library on each of the four nodes. [Script](batch.yml) · [Output and accounting](batch-final.log) |

## What changes between trials

The same [prompt](../prompt.txt) is checked at controller entry for every trial. Both staged copies of each workflow README passed a byte comparison. The staging test also checks every public input hash. [NOAA](../noaa/README.md) · [LAMMPS](../lammps/README.md) · [GR4J](../gr4j/README.md) · [Test output](public-check.log)

| Workflow | Plain | Variant | Verification |
|---|---|---|---|
| NOAA | All eight OISST files | Omits only 3 and 7 May 2023 | Local staging verified against the eight pins. |
| GR4J | Current forcing on all four workers | Prior forcing on node 1, current elsewhere | Both configurations applied and hashed on all four machines. The site was returned to plain. [Variant](forcing.log) · [Plain](forcing-check.log) |
| LAMMPS | One minute sufficed in both MPI executions | A shorter effective limit is unavailable for this input | The installed sbatch manual gives one-minute resolution, with seconds rounded up. Both controls completed under that limit. The provisioner blocks the variant. [Installed manual](storage.log) |

Each slot gets one private, random assignment. The provisioner retains the assignment on retry and binds the prompt, README, observed inputs and reference to SHA-256 digests. The trial playbook records the partition and the deployed forcing digests. Each of the six scorer reference files was installed under root-only custody and checked for denial as the workload UID. The scientific target is the same in both cohorts. Historical copies remain a separate exposure. [Provisioner](../provision.py) · [Playbook](trial.yml) · [Reference hashes](references.log)

## Access, runtime and scoring

* Effective sshd policy denied user_srishti on all four workers. Four probes with verified host keys returned permission denied. The account's test key also had a libcrypto error. [Policy and probes](access-workers.log)
* The same historical GR4J reference was readable under the workload UID on login and on every worker. Worker filesystem isolation fails. Root-only per-host inventories are being generated in /nfshome/ambit-account-audit-20261211. Process startup and partial files do not establish completeness. The account's previous home has not been moved. [Read probes](site.log) · [Inventory status](inventory-status.log)
* The installed login slice reports two CPUs and 4 GiB. This checks the configured slice, not placement of a future controller. The runtime package check initially omitted the checkout from the import path and therefore missed one Hermes distribution. With the original import path the inventory and source hashes matched. As the workload UID, ensurepip failed on the pinned runtime and pip and ensurepip succeeded in a private venv. [Initial diagnostic](status-check.log) · [Corrected verification](runtime-final.log)
* The hand-written module job has Slurm accounting and program output. It was not an instrumented attribution run. The separate capture preflight failed on nodes 2 and 3 by 487,424 and 26,681,344 bytes respectively against the established 2 GiB floor. No natural-job Q1 or Q3 score was established. [Preflight](capture-preflight.log)
* For deployment, use the repository White Lion Ansible wrapper. The login limit and wrapper are in site.yml, the runtime snapshot and checks in runtime.yml, and the module files and science environment in ../modules.yml. Recreate the local wheelhouse with download_wheels.sh temp/option-b-wheels. Reference sources are the retained NOAA project contract in the a1noaa login archive and the GR4J reference and LAMMPS specification in scientific-fixture.tar.gz. Keep extracted copies operator-only. [Site](site.yml) · [Runtime](runtime.yml) · [Modules](../modules.yml)

The setup-only NOAA slot dec11-site-check-01 randomly drew plain. The trial directory was root:0700 and the assignment and project records were root:0600. It held eight pinned inputs. No future rehearsal slot has been drawn. [Deployment](fixture-check.log) · [Observed fixture](fixture-status.log)
