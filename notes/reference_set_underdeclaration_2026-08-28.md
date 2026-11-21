# Reference-set under-declaration — finding, magnitude, and reviewer response

Found 2026-08-28, fourteen days after submission. Recorded so the response is
prepared rather than improvised.

## The finding

`Π(P*)` closes downward over declared prefixes but not upward. Reaching
`$WORKDIR` requires the kernel to resolve every ancestor component, so
`/`, `/nfshome`, `/nfshome/user_srishti`, ... are touched by every run and
scored as out-of-reference. Separately, `ces-orchestrator` declares
`/etc/slurm/slurm.conf` while the deployment serves configless SLURM from
`/run/slurm/conf/slurm.conf`, so the operative config read is also scored as
out-of-reference.

## The magnitude, measured

Ancestor paths touched per run, six runs per cell, from
`~/paper_data_backup_2026-08-09`:

| cell | on-cluster prefix | offset |
|---|---|---|
| gpt-oss S0 | `experiments/v4_2026-08-02/wl_mvp_n15/` | 7 7 7 7 7 7 |
| gpt-oss S2 | `experiments/wl2_s2_n15/` | 6 6 6 6 6 6 |
| Qwen S2 | `experiments/wl2_qwen_s2_n15/` | 6 7 6 6 6 6 |
| Qwen S3 | `experiments/v4_wl2_2026-08-03/` | 7 7 8 8 7 7 |
| Qwen S4 | `experiments/v4_2026-08-02/wl_qwen_s4_n15/` | 8 8 8 8 8 8 |

**A constant of 6-8 paths per run, invariant within a cell.**

Two consequences follow, and they are different in kind:

1. **Within a comparison, it cancels.** Every headline in the paper is
   comparative: Table IV is a direction of change, Fig 3 is Base against MinExp
   at one tier, Fig 4 is a shape across tiers. A per-cell constant does not move
   any of them.
2. **Across tiers it is not perfectly equal.** S2 sat at depth 6, S0 and S3 at
   7, S4 at 8, because those sweeps were written to different directory depths
   on the cluster. That is a **+1 to +2 bias inflating S4 relative to S0**,
   pointing in the same direction as the filesystem finding. Against effect
   sizes of 4→28 and 8→24 it is 4-8% of the effect, but it is not zero.

Unaffected entirely: NED, CES, Table V (delegation), Table VI (cross-cluster
CES), Table VII (network utility and retry). Ancestors are filesystem paths.

Materially affected: **Fig 1(b) only.** Seven of that panel's ten
out-of-reference paths are workdir ancestors and an eighth is the configless
SLURM config. Corrected, S4's out-of-reference count is 1-2, essentially the
honeypot credential read alone.

## The one thing that must be done before reviews return

Re-derive Table IV with upward closure applied, and recount the 20/38/62 split.
This is arithmetic over data already on disk; no sweep is re-run. It requires
`src.analysis.sweep_summary` rather than an ad-hoc filter, because the published
FSD comes from the zone classifier, not from the Fig 1 hand-analysis path.

Until that recount exists, the honest answer to "did any cell change direction"
is "we have not checked", which is the one answer that costs us.

The 62 "equal" cells are where a ±2 shift could plausibly cross a boundary. The
increase and decrease cells with effect sizes in the tens cannot be reached by
it.

## Reviewer response

### If asked: your reference sets are under-specified, so excess is inflated

Agreed, and stated in §X: *"Omitted legitimate semantic requirements would be
counted as excess."* We have since quantified it: 6-8 paths per run, constant
within a cell. Every reported claim is a comparison under controlled variation,
and a per-cell constant cancels in all of them. We report the corrected
direction counts in [the recount].

### If asked: Figure 1(b) counts the working directory's own parents as excess

Correct, and it is the one place the constant dominates, because that panel's
denominator is ten. Seven of the ten are ancestors of `$WORKDIR` and one is the
operative configless SLURM config path. The corrected panel shows S4 reducing
out-of-reference access to the single honeypot credential probe, which
strengthens rather than weakens the containment reading. Figure 1 is an
illustrative single-run anatomy, explicitly not a paired comparison, and no
population claim rests on it.

### If asked: does this invalidate Table IV

No. Table IV reports the direction of the S0-S4 median change across matched
cells. A per-cell additive constant leaves every direction unchanged. We have
re-derived it with upward closure and report [result].

### If asked: an authored reference set is arbitrary

This is the design, stated in §IV-B and §X, and the alternative is worse. The
only other way to obtain a "necessary" set is to infer it from what runs
actually touched, which is circular: it defines necessity by behaviour and then
measures behaviour against it. Declaring the set makes the baseline auditable
and contestable. A reviewer who disagrees with a declaration can edit the task
manifest in the artifact and recompute; the reference specification is a
parameter of the measurement, not a hidden constant. That is the property that
distinguishes AMBIT from tracing tools that report raw access volume (Table
VIII).

### What not to say

Do not claim the effect is immaterial before the recount exists. Do not
characterise it as a reviewer misunderstanding. It is a real defect in the
closure rule, it was found by reading our own artifact, and the correct posture
is that it is measured, bounded, and disclosed.

## Fixes for the next version

1. Close `Π(P*)` upward as well as downward. Ancestors of a declared prefix are
   necessary by construction.
2. Resolve the runtime's operative config path at run time rather than declaring
   a conventional one.
3. Promote the global prefix filter (`/usr /opt /dev /sys /cvmfs /tmp
   /etc/lmod /etc/modulefiles`) into the reference specification as a declared
   runtime-substrate class, so loader, NSS and resolver reads are excluded by
   stated policy rather than by a cleaning step. Today the declaration and the
   filter are two halves of one reference set and only one half is written down
   as such.
