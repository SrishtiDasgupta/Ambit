# Controller exit and credential snapshots — 2026-11-19

The controller sends observational proposals without waiting for the receiver.
A live sample can therefore miss a process that exits after sending its last
message. Earlier runs showed both a missing terminal proposal and a failure
to finish reading the live process. The launcher separately observes process
exit and saves its identity and return code in `task-exit.json`.

The receiver and launcher now serialize proposal admission and publication of
the trusted exit record using the same per-run lock. The launcher publishes the
exit after reaping the workload. Proposals that arrive after that record are
closed out. Any snapshot already in flight completes or records a failure
before the exit record is published. The workflow sends no new messages and
does not wait for the recorder during execution.

When the receiver misses the terminal proposal, or an accepted last proposal
cannot be sampled because the enrolled process's procfs entry is unavailable,
the recorder retains an exit-bound diagnostic in `credential-prefix.json`.
Only an exact process procfs path and a supported missing-process error can
identify the latter case. Other read or write errors retain their original
failure behavior. The diagnostic distinguishes whether the final proposal was
received, which recorded snapshot was unavailable when known, and how many
earlier snapshots independently replay. It binds the trusted exit, launch
plan, journal and credential evidence by digest. The verifier recomputes those
bindings from the saved sources.

The exit-bound prefix uses `ambit.controller-credential-prefix/v0.2`. It
remains incomplete and is published through the existing incomplete launch
path. Complete captures and the earlier prefix reader retain their original
formats. The recorder leaves missing terminal metadata and missing snapshots
explicit. A process exit does not establish workflow success or credential
absence. Credential samples still cover configured environment names at
sampled times. Exact credential use in a provider request remains outside
this change.

Validation covers receipt followed by disappearance before and after the
environment read, a Linux child that sends its terminal message and exits
before the receiver reads procfs, rejection after the observed exit, replay
with a substituted exit, and an unrelated missing file. Historical packages
are left sealed. No LAMMPS or provider call is needed to test this race.
