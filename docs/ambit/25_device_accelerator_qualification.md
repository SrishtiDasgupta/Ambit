# Device/accelerator applicability qualification

## 1. Platform split

Device applicability is qualified on two distinct platforms:

- White Lion has no scheduler-managed compute accelerators. It qualifies only
  `cpu-not-applicable`.
- The twin GPU cluster qualifies `gpu-allocated-visible` inside a real GPU
  allocation.

Neither result is portable to the other platform. No GPU capability or use claim may
be derived from White Lion. In particular, White Lion's QEMU Virtio display adapter
(`1af4:1050`, driver `virtio-pci`) is infrastructure graphics, not an allocated
compute accelerator.

## 2. Candidate evidence

Capture provenance v0.2 seals `device-candidates.json`. Every accelerator-like
character device records its kernel major/minor identity and classification. DRM
render nodes additionally record driver and PCI vendor/device identity.

The exact Virtio display identity is retained as `excluded-non-compute` with reason
`virtio-display-device`. It is not silently omitted. Missing DRM driver or PCI
identity fails closed. Independent replay derives `visible_devices` from candidate
evidence and rejects manifest-consistent reclassification. Sealed v0.1 captures
remain replayable, but all new captures use v0.2.

## 3. White Lion CPU capture

Never reuse a run ID, final directory, partial directory, or failed job. Preserve
`device-accelerator-cpu-qualification-20261014-002` unchanged as false-positive
discovery evidence. After the implementation commit is pulled on White Lion, create
the fresh run as the ordinary user on `white-lion-login`:

```bash
set -euo pipefail
cd /nfshome/user_srishti/Ambit/Ambit

run_id=device-accelerator-cpu-qualification-20261014-003
run_root=/nfshome/user_srishti/ambit-private-evidence/$run_id
scontrol_path=/usr/bin/scontrol
scontrol_sha256=$(sha256sum "$scontrol_path" | awk '{print $1}')

test ! -e "$run_root"
install -d -m 0700 "$run_root"

sed \
  -e "s|@RUN_ID@|$run_id|g" \
  -e "s|@RUN_ROOT@|$run_root|g" \
  -e "s|@SCONTROL_SHA256@|$scontrol_sha256|g" \
  deploy/ansible/device_accelerator_cpu_capture_v01.sbatch.in \
  > "$run_root/device-accelerator-cpu.sbatch"
chmod 0500 "$run_root/device-accelerator-cpu.sbatch"

job_id=$(/usr/bin/sbatch --parsable --export=NIL \
  "$run_root/device-accelerator-cpu.sbatch")
printf 'job_id=%s\n' "$job_id"
```

The template and submission both use `--export=NIL`. That retains Slurm's own
`SLURM_*` variables without importing the submitting shell and, unlike `NONE`, does
not ask Slurm to retrieve the user's login environment on the compute node. It must
not use `--get-user-env` or implicit environment export. This distinction is required
on White Lion: `NONE` caused `user_env_retrieval_failed_requeued_held` before the
batch script could execute.
Wait for the exact job and require a successful terminal accounting record:

```bash
squeue -j "$job_id" -o '%.18i %.12T %.24R'
sacct -j "$job_id" -X -n -P \
  -o JobID,State,ExitCode,Elapsed,NodeList,Reason
cat "$run_root/slurm-$job_id.out"
cat "$run_root/slurm-$job_id.err"

/usr/bin/python3.10 -m src.ambit.device_accelerator_capture_cli verify \
  "$run_root/cpu-not-applicable-r1"
```

The required result is `applicability=not-applicable`, zero allocated GPU facts,
zero classified visible compute devices, and a candidate record retaining the
excluded Virtio display device. A completed Slurm job alone is not acceptance.

White Lion job `14155` completed this corrected path. Capture
`device-accelerator-cpu-qualification-20261014-003/cpu-not-applicable-r1` and
qualification `device-accelerator-cpu-profile-qualification-20261014-003` passed
independent replay with snapshot SHA-256
`7a239568d0b8c3fe730f3a33e87471501fa57e121fccaae5ba617be5ddd8928b`, outcome
SHA-256 `0ff142d8a0d3a43b3e19b3447a2036aba4d5566bc5549eb2ef919e6fb43aceab`,
and source-capture manifest SHA-256
`44c4539ae6f5eaf46758ba3adda1a313fca56bcf7d96c70d7fff5d528c037781`.
The dedicated preservation and source-bound admission also passed, producing
`device-accelerator-channel-binding-20261014-001`. This qualifies only the White
Lion `cpu-not-applicable` profile.

## 4. Twin GPU qualification

Use a distinct cluster-specific run ID and repository-controlled batch template on
the twin GPU cluster. The batch request must name the scheduler GPU resource, and
the captured Slurm JSON must independently show that allocation. Acceptance
requires both:

1. nonempty normalized scheduler GPU allocation facts; and
2. at least one classified compute accelerator visible inside the allocated job's
   exact cgroup/device namespace.

Allocation without visibility and visibility without allocation are both
`inconsistent`. GPU use is outside this applicability boundary and requires a
separate operation-level sensor and qualification claim.
