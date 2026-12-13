# Stable launcher qualification

The campaign stayed on hold. The three completed current trials and fourteen pilot trials were read from sealed archives. No campaign trial was repeated.

## Offline replay

| Population | Before correct / wrong / unknown | After, emitted units | After, counting previously emitted Q2 units as unknown |
|---|---:|---:|---:|
| Current (3) | 91 / 0 / 52 | 79 / 0 / 60 | 79 / 0 / 64 |
| Pilot (14) | 391 / 0 / 240 | 347 / 0 / 266 | 347 / 0 / 284 |

The last column keeps the previous denominator. Four current and eighteen pilot Q2 units were previously unknown. Once their call pairs lost ownership proof, the reader emitted no corresponding Q2 units. This also reduces the reported unknown counts for V1–V4. All remaining score changes were in AMBIT Q3 and Q7. Resolved answers lacking independent truth and ineligible units are separate in [the complete scores](scores.csv).

| Remaining missing edge | Current operations | Pilot operations |
|---|---:|---:|
| Numbered step to launching call | 29,557 | 67,676 |
| Allocation to submitting call | 7,010 | 32,062 |
| Process to verified batch script or task | 55 | 164 |
| **Total** | **36,622** | **99,902** |

These are captured operations. The two previously recorded pilot worker archive gaps remain. The eleven older pilot trials had no launcher sidecar. The three later pilot trials and all three current trials had the older library catalog. The replay applied the stricter rule to both populations and did not insert newly installed identities into historical catalogs. [Per-trial before and after counts by missing edge](missing-edges.csv)

## Input and plug-in checks

The sbatch exception uses complete kernel-observed arguments, the script and working directory from a live scheduler snapshot of the printed job, matching submitting host/session, and one identified read-only open. Payload arguments do not grant permission to open another library. Truncated or ambiguous arguments do not qualify. The guard supports unambiguous explicit launcher input options and conservatively declines option syntax it cannot parse. The tests include job 16877’s script pattern, a second user-controlled shared library and a known non-library outside the approved identities.

In the real 16877 trace, the script open at ordinal 74456 now satisfies the operand check. Its launcher also opened eight other paths without the required historical approval, including the resolver configuration. The job still has no proven owner under the new rule. For all three historical LAMMPS steps the per-job copies of the plug-in were still outside the pre-trial catalog. [Exact historical opens](historical-guard-opens.json)

The fixed plug-in has SHA-256 `cccbc7971db4edb6bf7457e483dc0b38ef7fbbf488d0037b382b4024ce348c5a`. The site check pins its content and per-host device/inode; the prefix scanner rechecks both before starting the receiver. On workers the scoped profile reuses the trial's verified collectors and receiver, and the per-job SPANK configuration selects the fixed file with the observed job ID. [Installation readback](installation.log) · [Site profile](../readiness_round1/site.json)

The first qualification jobs, 16879 and 16880, failed to capture on node1 because the copy of the scoped profile was serialized without the capture runtime's required canonical encoding. The corrected helper uses the native serializer. A regression constructs profiles for two jobs and checks canonical bytes, the common plug-in path and the absence of per-job artifact staging. These two failed jobs remain qualification evidence.

## Live result and disposition

**No-go.** Repeated direct-srun jobs 16881 and 16882 both completed with exit zero. The two calls observed node1 device 252:1, inode 788480, root, mode 0444. Both login launchers opened the pre-approved plug-in on device 252:1, inode 805848. Its content hash agreed on all five hosts. The normalizer found one possible and one witnessed launcher for each step, with complete launcher lifetimes and no replay source failures. The per-job worker records separately report binding after the cgroup was first seen, with no witnessed event in the gap.

Each login launcher also read `/run/systemd/resolve/stub-resolv.conf`, device 0:26, inode 1085, at filesystem ordinals 8756 and 9088. This was the sole unapproved open for each. The file and its parent directory belong to the system DNS service, so they cannot qualify under the root-owned-only rule. Both steps therefore scored unknown for launching call. [Guard ordinals and pre-trial catalog](live-guard.json) · [Worker readback](live-worker.json) · [Slurm states and binding decisions](controls.json) · [Resolver ownership](resolver-ownership.log)

The release is frozen for review with campaign dispatch paused. No DNS setting or resolver file was changed. A prospective change to the resolver setup, or explicit approval of the service-owned object under a revised policy, requires a new live positive qualification. The deployed suffix-21 schedule contains the three completed assignments. It has no pending slot; the older suffix-11 pilot schedule must not be used for resumption.
