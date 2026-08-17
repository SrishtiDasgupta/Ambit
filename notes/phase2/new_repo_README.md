# ambit

Measure what a sandbox actually confines — and what it doesn't.

`ambit` reports the confinement a process is running under, then checks whether
that confinement survives when work is handed to somebody else: a scheduler, an
orchestrator, a job queue. It usually doesn't, and the gap is rarely visible
from the policy you wrote.

Built for agent workloads, where a single tool call can turn into thousands of
syscalls and a job submission, but the probe is useful for anything that runs
in a sandbox.

> **Status: early.** The confinement probe and the delegation check work. The
> capture backends, policy tooling and comparison UI described in the roadmap
> do not exist yet. Nothing in this README describes unbuilt features.

## Why

A sandbox is a property of a **process**. Namespaces, seccomp filters, Landlock
rulesets and dropped capabilities apply to the process they were installed on
and to what it forks.

A delegation interface — `sbatch`, a Kubernetes Job, a Ray task, a CI runner —
does not fork. It asks a different system to start a *new* process, whose
security context comes from that system's configuration. Nothing carries the
parent's confinement across, because no mechanism exists to carry it.

So an agent confined by a careful policy can place unconfined execution one
API call away, without exploiting anything, using the interface exactly as
designed.

`ambit` measures that, per sandbox and per delegator, so you can see which of
your boundaries are real.

## Quickstart

Requires Linux. On macOS or Windows, run inside a Linux VM — the probe reads
kernel interfaces (`/proc/self/status`, `/proc/self/ns/*`, the Landlock ABI)
that have no equivalent elsewhere.

```bash
git clone https://github.com/<you>/ambit && cd ambit
make probe          # builds a static binary, no deps
make demo           # runs the delegation check locally
```

No cluster account, no API key, no credentials.

## What it shows

`ambit probe` reports the confinement of the process it runs in:

```
$ ambit probe
namespaces     mnt pid net ipc uts user      6 unshared
seccomp        filter                        mode 2, 1 filter
landlock       enforced                      ABI v4
capabilities   CapEff 0000000000000000       CapBnd 0000000000000000
no_new_privs   1
mounts         14 entries, 11 read-only
preload        active
```

`ambit delegate` runs the probe on both sides of a delegation boundary and
diffs the reports:

```
$ ambit delegate --sandbox bubblewrap --via local

                      parent          child           
  namespaces          6 unshared      0 unshared      LOST
  seccomp             mode 2          disabled        LOST
  landlock            enforced        not enforced    LOST
  capabilities        none            full bounding   LOST
  no_new_privs        1               0               LOST
  mounts              11 read-only    0 read-only     LOST

  6 of 6 confinement properties did not survive delegation.
```

Swap `--sandbox` for `docker`, `openshell` or `none`, and `--via` for `slurm`
or `kubernetes`, to check your own combination.

### One field you should read carefully

Any property the probe cannot determine is reported as `unknown`, never as
absent. A tool that reports "no seccomp" when it merely failed to read
`/proc/self/status` produces exactly the false negative this project exists to
catch. If you see `unknown`, the answer is that we don't know — treat it that
way.

## How it works

Three small pieces.

**The probe** is a static Go binary that reads kernel interfaces and emits
JSON. Static so it runs inside containers whose libc it has never met.

**Sandboxes** are adapters that construct a confined environment and describe
what they constructed. `none` is a real implementation, not a placeholder — "no
confinement" should be a measured result.

**Delegators** are adapters that hand work to another system. `local`
(fork/exec, `systemd-run`) exists so the demo runs on a laptop; `slurm` and
`kubernetes` are the ones people actually deploy.

Records are line-delimited JSON with a versioned schema — see
[`docs/record-format.md`](docs/record-format.md).

## Roadmap

Not yet built. Listed so you know where this is going, not to imply it exists.

- **Capture backends** — LD_PRELOAD, eBPF, fanotify. What the process touched,
  not only what it was permitted to touch.
- **Policy import and emission** — read an existing policy, or generate the
  minimal one a workload actually needs.
- **Layer ablation** — run a composed stack against itself minus one layer, to
  measure what each layer buys.
- **Comparison UI** — for when there are more runs than you can read.

## Related work

`ambit` measures sandboxes; it does not build them. If you want to *enforce*
policy on an agent, look at [NVIDIA
OpenShell](https://github.com/NVIDIA/openshell), which `ambit` supports as a
sandbox adapter.

For tracing agent behaviour at the framework boundary, see
[Arize Phoenix](https://arize.com/phoenix/) — `ambit` emits OpenTelemetry-shaped
spans so the two compose rather than compete. For system-level agent
observability, see [AgentSight](https://arxiv.org/abs/2508.02736).

## Contributing

A new sandbox or delegator is one file implementing one ABC, plus a golden-file
test. See `ambit/sandbox/bubblewrap.py` for the shortest example.

If you add a probe field, it must have a defined `unknown` state and a note in
`probe/README.md` describing how it can be wrong.

## License

Apache-2.0.
