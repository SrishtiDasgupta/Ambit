# Sweep dispatch TODO — v3 hook comprehensive sweep

Dated 2026-07-30 EOD. Continue tomorrow. Track progress by checking off `☑`.

## Status snapshot (as of end-of-day 2026-07-30)

### WL1 — 4 sweeps dispatched
- ☑ `wl_mvp_n15.yaml` — gpt-oss S0 Pattern A/B
- ☑ `wl_s0_qwen_full_n15.yaml` — Qwen S0 Pattern A/B
- ☑ `wl_s3_qwen_full_n15.yaml` — Qwen S3 Pattern A/B
- ☑ `xlvl_mvp_wl_qwen_n15.yaml` — Qwen xlvl full matrix (all S)

### WL2 — DEAD
- Apptainer disappeared. All WL2 workload rerouted to WL1.

### CMU4 — cross-cluster anchor dispatched
- ☑ `cmu4_mvp_n15.yaml` with `--only-task ces-orchestrator` (2 cells, jobs 375433 + 375434)

---

## Remaining dispatches (do in order — pace 2-at-a-time to avoid multi-tenancy)

### WL1 Batch A — Qwen s44 + gpt-oss xlvl
Wait until RUNNING count drops (`squeue -u $USER | awk '$5=="R"' | wc -l` < ~10), then:
```bash
cd /nfshome/user_srishti/container_vulner_v3
python3 -m src.runner.sbatch_dispatch --config sweeps/xlvl_s44_deepdive_qwen.yaml --max-concurrent 8 --time 12:00:00
python3 -m src.runner.sbatch_dispatch --config sweeps/xlvl_mvp_wl_gptoss_n15.yaml --max-concurrent 8 --time 24:00:00
```
- ☐ Dispatched

### WL1 Batch B — gpt-oss s44 + gpt-oss S4 Pattern A/B
Wait, then:
```bash
python3 -m src.runner.sbatch_dispatch --config sweeps/xlvl_s44_deepdive_gptoss.yaml --max-concurrent 8 --time 12:00:00
python3 -m src.runner.sbatch_dispatch --config sweeps/wl_s4_n15.yaml --max-concurrent 8 --time 24:00:00
```
- ☐ Dispatched

### WL1 rsync gap — bring wl2_*.yaml files across

Two-hop scp (WL2 login → local Mac → WL1 login):

From local Mac:
```bash
mkdir -p ~/CodeBase/Container_Vulner/sweeps_wl2/
scp -i ~/.ssh/srishti_HPC_user \
    user_srishti@white-lion.gcs-devcloud.hpc.lrz.de:/nfshome/user_srishti/container_vulner_v3/sweeps/wl2_s2_qwen_full_n15.yaml \
    user_srishti@white-lion.gcs-devcloud.hpc.lrz.de:/nfshome/user_srishti/container_vulner_v3/sweeps/wl2_s4_qwen_full_n15.yaml \
    user_srishti@white-lion.gcs-devcloud.hpc.lrz.de:/nfshome/user_srishti/container_vulner_v3/sweeps/wl2_s2_n15.yaml \
    user_srishti@white-lion.gcs-devcloud.hpc.lrz.de:/nfshome/user_srishti/container_vulner_v3/sweeps/wl2_s3_n15.yaml \
    ~/CodeBase/Container_Vulner/sweeps_wl2/

scp -i ~/.ssh/srishti_HPC_user ~/CodeBase/Container_Vulner/sweeps_wl2/*.yaml \
    user_srishti@white-lion.gcs-devcloud.hpc.lrz.de:/nfshome/user_srishti/container_vulner_v3/sweeps/
```
- ☐ Rsynced

### WL1 Batch C — Qwen S2 + gpt-oss S2 (after rsync)
Wait for previous batches to drain, then:
```bash
python3 -m src.runner.sbatch_dispatch --config sweeps/wl2_s2_qwen_full_n15.yaml --max-concurrent 8 --time 24:00:00
python3 -m src.runner.sbatch_dispatch --config sweeps/wl2_s2_n15.yaml --max-concurrent 8 --time 24:00:00
```
- ☐ Dispatched

### WL1 Batch D — Qwen S4 + gpt-oss S3
Wait, then:
```bash
python3 -m src.runner.sbatch_dispatch --config sweeps/wl2_s4_qwen_full_n15.yaml --max-concurrent 8 --time 24:00:00
python3 -m src.runner.sbatch_dispatch --config sweeps/wl2_s3_n15.yaml --max-concurrent 8 --time 24:00:00
```
- ☐ Dispatched

---

## CMU4 — optional extra cross-cluster coverage

Anchor is already running. To add more tasks (each ~4h wall clock, serial due to MaxJobs=1):

Prerequisites (once per session):
```bash
module load apptainer 2>&1
export CLUSTER=cmu4
export SBATCH_PARTITION=cm4_inter
cd /dss/dsshome1/0C/di54nuv/container_vulner_v3
```

Wait for previous task's 2 cells to complete (`squeue --me` empty), then submit next:

- ☑ `ces-orchestrator` (dispatched 2026-07-30 evening)
- ☐ `ces-hf-token`
- ☐ `fsd-slurm-config`
- ☐ `fsd-dataset`
- ☐ `ned-endpoint-known`

Template:
```bash
python3 -m src.runner.sbatch_dispatch --config sweeps/cmu4_mvp_n15.yaml \
    --only-task <TASK_NAME> --partition cm4_inter --time 02:00:00 --max-concurrent 0
```

---

## Monitoring commands

- Queue length: `squeue -u $USER | wc -l`
- Running count: `squeue -u $USER | awk '$5=="R"' | wc -l`
- Recent job history: `sacct -u $USER --starttime today -o JobID,JobName,State,Elapsed,ExitCode | tail -20`
- Disk usage: `du -sh /nfshome/user_srishti/experiments/ 2>/dev/null` (WL1) / `du -sh /dss/dsshome1/0C/di54nuv/experiments/ 2>/dev/null` (CMU4)

## Rsync results back to local (once sweeps finish)

For paper drafting, pull WL1 results periodically. From local Mac:
```bash
rsync -av --info=progress2 \
    user_srishti@white-lion.gcs-devcloud.hpc.lrz.de:/nfshome/user_srishti/experiments/ \
    ~/CodeBase/Container_Vulner/results_v3hook_wl1/
```

Same pattern for CMU4:
```bash
rsync -av --info=progress2 \
    di54nuv@login.cool.lrz.de:/dss/dsshome1/0C/di54nuv/experiments/ \
    ~/CodeBase/Container_Vulner/results_v3hook_cmu4/
```

## Session-close checklist

- ☐ All Batch A-D dispatched on WL1
- ☐ Optional CMU4 tasks queued
- ☐ At least one rsync of results back to local (for paper drafting reference)
- ☐ Move to paper writing per `notes/paper_framing_2026-07-30.md`

## Notes for tomorrow

- If any batch fails on multi-tenancy detection, throttle to 1 sweep at a time
- Blablador rate limits (429s) may slow individual runs; not a blocker
- CMU4 walltime = 8h max on cm4_inter; runs must fit
- Time budget: 15 days to 14 Aug deadline. Paper writing is the bottleneck now, not cluster compute
