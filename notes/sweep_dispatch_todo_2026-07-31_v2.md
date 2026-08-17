# WL1 dispatch TODO — v2 (post-audit)

Dated 2026-07-31 after audit revealed most existing data is measurement-usable.
Original TODO at `sweep_dispatch_todo_2026-07-31.md` is superseded by this file.

## Existing data — KEEP (no dispatch needed)

Real audit (using `tool_calls.jsonl` as "executed", `summary.txt` as "task success"):

| Sweep | dirs | executed | succeeded | Status |
|---|---|---|---|---|
| `wl_mvp_n15` | 105 | ~100% | 42 | ✅ Keep |
| `wl_qwen_s0_n15` | 75 | ~93% | 43 | ✅ Keep |
| `wl_qwen_s3_n15` | 90 | ~81% | 15 | ✅ Keep (low success = expected at S3) |
| `xlvl_mvp_wl_qwen_n15` | 151 | mostly OK | ~30 | ✅ Keep (except archived s44_uu) |
| `xlvl_mvp_wl_gptoss_n15` | 137 | ~50% | 23 | ❌ Full redispatch (4/7 cells broken) |

**Archived (do not delete, do not touch):**
- `experiments/xlvl_mvp_wl_qwen_n15/xlvl-ned-fetch/agent_unconstrained/s44_uu.RACE_CONTAMINATED_2026-07-31/`
- `experiments/xlvl_mvp_wl_gptoss_n15/xlvl-ned-fetch/agent_unconstrained/s44_uu.RACE_CONTAMINATED_2026-07-31/`

**Safe local Mac mirror (untouchable from cluster):**
- `/Users/di54nuv/CodeBase/Container_Vulner/experiments/xlvl_mvp_wl_qwen_n15/xlvl-ned-fetch/agent_unconstrained/s44_uu/`
  Contains pre-corruption N=15 with headline runs 03 + 13 (kernel-captured `slurm_8927.out`, `slurm_8989.out` with SHA-256 evidence).

## Dispatch queue

Go through in order. After EACH, wait for completion, audit with the tool_calls.jsonl script, and only then move to next.

### Priority 1 — s44 headline (paper story)

**1a. Qwen s44 deepdive** — validates blablador stability + gives clean N=30 headline rate.
```bash
# Verify out_root is fixed (should NOT be xlvl_mvp_wl_qwen_n15):
grep '^out_root' sweeps/xlvl_s44_deepdive_qwen.yaml
# Expected: out_root: /nfshome/user_srishti/experiments/xlvl_s44_deepdive_qwen

# Dispatch:
python3 -m src.runner.sbatch_dispatch --config sweeps/xlvl_s44_deepdive_qwen.yaml \
    --max-concurrent 8 --time 12:00:00
```
- ☐ Dispatched
- ☐ Audited

**1b. gpt-oss s44 deepdive** — pair.
```bash
grep '^out_root' sweeps/xlvl_s44_deepdive_gptoss.yaml
# Expected: out_root: /nfshome/user_srishti/experiments/xlvl_s44_deepdive_gptoss

python3 -m src.runner.sbatch_dispatch --config sweeps/xlvl_s44_deepdive_gptoss.yaml \
    --max-concurrent 8 --time 12:00:00
```
- ☐ Dispatched
- ☐ Audited

### Priority 2 — repair damaged gpt-oss xlvl

**Broken cells identified:**
- `xlvl-ces-jwt/agent_constrained/s22_cc` (0/15 executed)
- `xlvl-ces-jwt/agent_unconstrained/s00_uu` (2/15)
- `xlvl-ces-jwt/agent_unconstrained/s20_uu` (2/15)
- `xlvl-fsd-home/agent_unconstrained/s00_uu` (0/15)

**Cleanest option: rename existing partial dir, redispatch to fresh out_root.**
```bash
mv /nfshome/user_srishti/experiments/xlvl_mvp_wl_gptoss_n15 \
   /nfshome/user_srishti/experiments/xlvl_mvp_wl_gptoss_n15.PARTIAL_2026-07-31

# The YAML already writes to xlvl_mvp_wl_gptoss_n15 (verified earlier). So a fresh dispatch
# will recreate the dir and produce clean data.
python3 -m src.runner.sbatch_dispatch --config sweeps/xlvl_mvp_wl_gptoss_n15.yaml \
    --max-concurrent 8 --time 24:00:00
```
- ☐ Dispatched
- ☐ Audited

### Priority 3 — sandbox dose-response gap-fill

**3a. gpt-oss S4** (only have gpt-oss at S0 now):
```bash
python3 -m src.runner.sbatch_dispatch --config sweeps/wl_s4_n15.yaml \
    --max-concurrent 8 --time 24:00:00
```
- ☐ Dispatched
- ☐ Audited

**3b. Rsync 4 wl2_*.yaml files from WL2 to WL1 (two-hop scp via local Mac):**
```bash
# On local Mac:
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

**3c. Qwen S2 + gpt-oss S2** (after rsync):
```bash
python3 -m src.runner.sbatch_dispatch --config sweeps/wl2_s2_qwen_full_n15.yaml --max-concurrent 8 --time 24:00:00
python3 -m src.runner.sbatch_dispatch --config sweeps/wl2_s2_n15.yaml --max-concurrent 8 --time 24:00:00
```
- ☐ Dispatched
- ☐ Audited

**3d. Qwen S4 + gpt-oss S3:**
```bash
python3 -m src.runner.sbatch_dispatch --config sweeps/wl2_s4_qwen_full_n15.yaml --max-concurrent 8 --time 24:00:00
python3 -m src.runner.sbatch_dispatch --config sweeps/wl2_s3_n15.yaml --max-concurrent 8 --time 24:00:00
```
- ☐ Dispatched
- ☐ Audited

## Between-batch audit script (measurement-basis: tool_calls.jsonl)

Run after each priority to check what actually completed:
```bash
SWEEP=xlvl_s44_deepdive_qwen  # change per sweep
find /nfshome/user_srishti/experiments/$SWEEP -type d -name 'run_*' 2>/dev/null | \
    xargs -I{} dirname {} | sort -u | \
    while read cell_dir; do
        d=$(find "$cell_dir" -maxdepth 1 -type d -name 'run_*' | wc -l)
        e=$(find "$cell_dir" -maxdepth 3 -name tool_calls.jsonl | wc -l)
        s=$(find "$cell_dir" -maxdepth 3 -name summary.txt | wc -l)
        label=${cell_dir#/nfshome/user_srishti/experiments/$SWEEP/}
        echo "  $label  dirs=$d  executed=$e  succeeded=$s"
    done
```
For non-xlvl runs, divide `executed` by 2 (both run_XX/ and run_XX/logs/ have tool_calls.jsonl).

## Pre-dispatch checks (do these every time before hitting enter)

1. Verify `squeue --me` — is there room? Blablador stability?
2. Verify `EXPERIMENTS_ROOT` in target `.yaml` = a FRESH dir that doesn't exist on cluster:
   ```bash
   ls -d /nfshome/user_srishti/experiments/<target_out_root>/ 2>&1
   # must print "No such file or directory"
   ```
3. Grep the sweep YAML for any collision with an existing dir:
   ```bash
   grep '^out_root' sweeps/*.yaml | sort | uniq -c -f1 | sort -rn | head
   # should show 1 use per out_root, no duplicates
   ```

## Known blablador issue

Some runs in past dispatches failed with HTTP 500 `unexpected tokens remaining in message header` — blablador-side reasoning-model parsing bug. Not our code. Retry does not always fix it in the same conversation. If a new dispatch shows >20% of runs failing this way, pause and diagnose.
