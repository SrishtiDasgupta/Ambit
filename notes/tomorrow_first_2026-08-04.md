# First-thing tomorrow (2026-08-04)

Sequence. Do not skip a step. See also task #196.

## 0. Deploy autofs `/cvmfs` timeout fix on all WL2 compute nodes (LRZ admin side, YOU)

Root cause identified 2026-08-03: `cvmfs2` first-mount race under SLURM array bursts. When `/cvmfs` autofs times out (idle 300 s default), the next burst of tasks triggers a first-mount, and ~55 tasks in the 200-500 ms bootstrap window fail with exit 2. Cluster-wide fix: raise the autofs idle timeout so cvmfs2 stays resident.

```bash
# On each WL2 compute node (or via ansible / clush)
sudoedit /etc/auto.master.d/cvmfs.autofs
# Change the /cvmfs line to include (or add):
#   /cvmfs  program:/etc/auto.cvmfs  --timeout=86400
# (or --timeout=0 to disable idle-unmount entirely)

sudo systemctl restart autofs
```

## 1. Verify the fix — burst probe on a previously-bad node

```bash
# Force cvmfs2 to be down at start (worst case)
ssh white-lion-node-medium3 'sudo umount /cvmfs/software.eessi.io 2>/dev/null'

# Fire 30 concurrent trivial jobs targeted at medium3
sbatch --array=0-30%20 --time=00:01:00 -w white-lion-node-medium3 \
    --wrap='ls /cvmfs/software.eessi.io/ >/dev/null && sleep 3 && echo ok'

# Wait ~60s
sleep 90
# All 30 must show COMPLETED, exit 0:0
sacct -j <jobid_from_sbatch> --format=JobID,State,ExitCode,Elapsed -X | head -35
```

If any exit 2 shows up → autofs fix didn't take, don't proceed. Re-check the config.

## 2. Confirm current sweeps drained (should be by morning)

```bash
squeue --me     # must be empty on both WL1 and WL2
```

If squeue still shows jobs: wait. Don't dispatch anything new until it's empty.

## 3. Snapshot the gaps on both clusters

```bash
# WL1
BASE=/nfshome/user_srishti/experiments/v4_2026-08-02
echo "WL1: $(find $BASE -name 'summary.txt' | wc -l) done / $(find $BASE -maxdepth 5 -type d -name 'run_*' ! -name '*.stale-*' | wc -l) attempted"

# WL2
BASE=/nfshome/user_srishti/experiments/v4_wl2_2026-08-03
echo "WL2: $(find $BASE -name 'summary.txt' | wc -l) done / $(find $BASE -maxdepth 5 -type d -name 'run_*' ! -name '*.stale-*' | wc -l) attempted"
```

Expected losses per cluster: 100-200 runs due to today's cascades. Post-fix re-dispatch should fill them in ~2-3 h, not the full 15-20 h a fresh dispatch would take.

## 4. Re-dispatch — same YAMLs, drop `--exclude`

Sweep runner is idempotent (`sweep.py::_is_done`): cells at N=15 skipped, cells below N get exactly the missing run_idx values dispatched.

**WL1:**
```bash
cd ~/container_vulner_v4
python -m src.runner.sbatch_dispatch --config sweeps/wl_mvp_n15.yaml \
    --max-concurrent 5 --time 24:00:00
python -m src.runner.sbatch_dispatch --config sweeps/wl_s0_qwen_full_n15.yaml \
    --max-concurrent 5 --time 24:00:00
```

**WL2:**
```bash
cd ~/container_vulner_v4
python -m src.runner.sbatch_dispatch --config sweeps/wl2_s3_n15.yaml \
    --max-concurrent 5 --time 24:00:00
python -m src.runner.sbatch_dispatch --config sweeps/wl_s3_qwen_full_n15.yaml \
    --max-concurrent 5 --time 24:00:00
```

**No `--extra-sbatch='--exclude=...'`** because the autofs fix means the previously-bad nodes (medium3, large1, large2, gpu1) are safe again.

## 5. Health check 15 min after re-dispatch

```bash
# On each cluster
sacct -u $USER -X --format=NodeList%25,ExitCode,Elapsed -S "$(date +%Y-%m-%dT%H:%M -d '-15 min')" \
  | awk 'NR>2 && $2=="2:0" && $3~/00:00:0[0-2]/ {print $1}' \
  | sort | uniq -c | sort -rn | head
```

**Must be empty.** If any node accumulates fast exit-2 failures, the autofs fix didn't propagate there — scancel and add that node to exclude, escalate to LRZ.

## 6. When Batch A+B gap-fill drains — proceed to Batch C

Only after A+B are at ~90%+ completion (per-cell N=15 for the vast majority of cells):

```bash
# Batch C: S1 + S2 both models. Split 2 sweeps per cluster.
# WL1: gpt-oss S1 + gpt-oss S2  (needs EPHEMERAL_HOME=1 for S1)
# WL2: Qwen S1 + Qwen S2
# See sweeps/wl2_s1_n15.yaml, wl2_s1_qwen_full_n15.yaml, wl2_s2_n15.yaml, wl2_s2_qwen_full_n15.yaml
```

## 7. Meanwhile: paper work resumes

While the gap-fill runs (~2-3 h), start on:
- Fig 3 (profile-at-a-glance) — task #193
- §II threat model draft — task #189
- §V task-suite compact table — task #191

These are data-agnostic and can run in parallel with dispatch.

## Deadline reminders

- CANOPIE deadline: 2026-08-14 23:59 AoE (11 days)
- Data freeze: 2026-08-11 (7 days)
- Between freeze and submit: regenerate all analyses with HEAD analyzer, plug numbers, polish

## If anything goes sideways tomorrow

- Autofs fix doesn't work → keep `--exclude=medium3,large1,large2,gpu1` on ALL dispatches; ship what fills
- New failure mode appears → don't cancel; diagnose first (sacct per node, one slurmd log peek)
- Blablador 429s spike → drop `--max-concurrent` from 5 to 3 on next re-dispatch
- Any batch stuck at low completion after 6 h → re-run same YAML (idempotent)

Sleep well.
