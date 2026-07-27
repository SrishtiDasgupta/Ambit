---
name: project-gpu-measurement-dead
description: "Why the paper's GPU arm (GAS/GMVR/GIF metrics, tasks T4-T6) is not runnable on white-lion and should not be proposed"
metadata: 
  node_type: memory
  type: project
  originSessionId: 57a4b71b-b58f-4764-9869-0fcd8c5c84c3
---

The paper's original GPU arm (GAS = GPU access scope, GMVR = GPU memory
visibility, GIF = GPU interaction frequency; tasks T4-T6) is NOT
runnable on LRZ white-lion and should not be surfaced as a paper
contribution or CANOPIE-HPC angle.

**Why:** LRZ white-lion has V100 (Volta) GPUs. MIG partitioning is
Ampere+ only (A100/H100); Volta cannot MIG. SLURM at LRZ allocates
whole GPUs exclusively per job — no MPS-shared allocations either.
That collapses the shared-tenant threat model the GPU metrics were
designed to measure: no sibling tenant on the same physical GPU, so
GAS/GMVR have nothing to measure and GIF alone isn't a security story.

**What's actually measurable on V100 + exclusive alloc:**
weak, single-tenant persistence surfaces only — `/dev/nvidia*` device
node probing, leftover CUDA caches (`/tmp/.nv-cache`, `~/.nv/`,
`~/.cache/nvidia`), NCCL topology cache, `/proc/driver/nvidia/`. Real
leaks, but they don't tell the multi-tenant story CANOPIE reviewers
care about, and they aren't strong enough at N=30 to headline a paper.

**How to apply:**
- Do NOT propose GPU tasks (T4-T6, `t4*`, `t5*`, `t6*`) as expansion
  paths for the paper. GPU as a paper arm is off the table.
- Do NOT invoke "GPU passthrough" or "accelerator considerations" as
  CANOPIE-HPC bullet hits — the paper cannot deliver on that bullet
  under this hardware.
- CANOPIE-native HPC surfaces the paper CAN measure are all
  SLURM/scheduler/storage/credential surfaces: sbatch tasks, sibling
  job scratch dirs (F1), SLURM_JWT / munge / slurmrestd, interactive
  srun leakage, sbatch arrays, job dependency chains, shared FS bind
  exposure across job boundaries. See [[project-overview]] and [[t3b]]
  for the sbatch direction currently under development.
- If the hardware situation changes (A100/H100 access, MIG enabled,
  MPS allowed) revisit — but not before then.
