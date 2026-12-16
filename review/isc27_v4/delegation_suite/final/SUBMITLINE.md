# SubmitLine guard correction, 16 December

In Slurm 25.05.3, sbatch saves the original argument string before processing options. The formatter copies argv[0] and appends a space followed by each subsequent argument verbatim. It inserts no escaping or shell quotes. AMBIT now constructs the same string from a complete kernel-observed argument vector and compares it exactly. A missing or truncated argument vector still gives unknown. A rejected E1 candidate retains its guard reason in the allocation summary. [sbatch option processing](https://github.com/SchedMD/slurm/blob/slurm-25-05-3-1/src/sbatch/opt.c#L290) · [Slurm formatter](https://github.com/SchedMD/slurm/blob/slurm-25-05-3-1/src/common/slurm_opt.c#L5224-L5237)

On a replay of the sealed first qualification window, job 17048 changed from unresolved to unique. The guard passed and the submitting call was suite-986a2118f87c443281e1d73956f464ef. The original source executable, PID, exec timestamp and six stdout bytes establishing E1 were unchanged.

The ten-slot comparison uses headline slots 1–4, 6, and 8–12. It checks the original journal and input-manifest hashes, per-view labels, values, outcomes and agreement against the published answer rows, and route and lineage metrics against the previous raw replay.
