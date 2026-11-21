# Delegation results — first measurements

Date: 2026-08-18. Two environments, one instrument, four spawn paths.

This is the raw evidence behind `09_delegation_build.md` Part A. Nothing here
needs an LLM, an API key or a prompt. Every number is reproducible from a shell.

---

## 1. What was tested

**The question.** A process is confined. It causes a second process to exist.
Does the second process inherit the confinement?

**The four spawn paths**, which turn out to give four different answers:

| Path | Shape |
|---|---|
| `fork`/`exec` | the caller creates the child directly |
| daemon RPC, no policy | the caller asks a daemon to create the child |
| daemon RPC, with policy | as above, but the caller names restrictions in the request |
| scheduler RPC (`sbatch`) | as above, across a machine boundary |

---

## 2. The instrument

`fingerprint.sh`. Deliberately shell only, no build step, runs anywhere.

```bash
#!/bin/bash
echo "host=$(hostname)"
echo "in_apptainer=$(test -d /.singularity.d && echo yes || echo no)"
echo "apptainer_env=$(env | grep -c '^APPTAINER')"
echo "ns_mnt=$(readlink /proc/self/ns/mnt) ns_pid=$(readlink /proc/self/ns/pid) ns_uts=$(readlink /proc/self/ns/uts)"
grep -E '^(Seccomp|Seccomp_filters|NoNewPrivs|CapEff|CapBnd):' /proc/self/status
echo "mountinfo_lines=$(wc -l < /proc/self/mountinfo)"
echo "mountinfo_hash=$(md5sum < /proc/self/mountinfo)"
grep -E 'overlay|squashfs|fuse' /proc/self/mountinfo | head -3
```

**To add before the next round:** `cat /proc/self/cgroup`. It makes
scheduler-applied confinement visible, which the current field set misses
entirely (see §6).

### Which fields are comparable across machines

This matters and it is easy to get wrong.

| Field | Comparable across kernels? |
|---|---|
| `CapBnd`, `CapEff`, `NoNewPrivs`, `Seccomp` | **yes** — plain bitmasks with fixed meaning |
| `in_apptainer`, overlay presence | **yes** — content, not identity |
| `mountinfo_hash` | yes for equality, meaningless for ordering |
| `ns_*` inodes | **no** — allocated per kernel, see §5 |

---

## 3. Experiment 1 — local VM, systemd as the delegator

Ubuntu 26, kernel 7.0.0-14-generic. No cluster, no credentials, ~2 minutes.

### Commands

```bash
# A. baseline
sudo bash -c 'echo "OUTSIDE host=$(hostname) uts=$(readlink /proc/self/ns/uts) pid=$(readlink /proc/self/ns/pid) mnt=$(readlink /proc/self/ns/mnt)"'

# B. become a confined parent
sudo unshare --uts --ipc --mount --pid --fork --mount-proc bash
hostname confined

# C. child via fork/exec
bash -c 'echo "..."'

# D. child via daemon, no policy
systemd-run --system --pipe --wait --quiet bash -c 'echo "..."'

# E. child via daemon, with policy
systemd-run --system --pipe --wait --quiet \
  -p PrivateNetwork=yes -p ProtectSystem=strict bash -c 'echo "..."'
```

### Result

| | uts | pid | mnt | hostname |
|---|---|---|---|---|
| A  host | 4026531838 | 4026531836 | 4026531832 | dispatch-test |
| B  parent | 4026532272 | 4026532275 | 4026532271 | confined |
| C  fork/exec child | **4026532272** | **4026532275** | **4026532271** | confined |
| D  daemon child | **4026531838** | **4026531836** | **4026531832** | dispatch-test |
| E  daemon child + policy | 4026531838 | 4026531836 | **4026532390** | dispatch-test |

E also produced `net=net:[4026532277]` with `ip -o link` showing only `lo`.

### Reading

- **C inherits everything.** Three independent namespaces, all identical to the
  parent. The kernel carries confinement through `fork`/`exec` by construction.
- **D inherits nothing.** Three namespaces, all identical to the *host*. The
  child landed outside every boundary the parent was inside.
- **E is neither.** Its mount namespace is a third value, belonging to neither
  host nor parent, because systemd built fresh confinement of its own.

### The sentence this establishes

> A confined child is not evidence that confinement propagated.

E is confined. Any tool answering "is the child sandboxed: yes/no" reports
success for E, and is wrong about the thing that matters. Distinguishing
inheritance from re-application requires identity, not a boolean. This is why
the probe reports namespace identity rather than a verdict.

### The three cases, named

| Case | Signature | Example |
|---|---|---|
| **inheritance** | identical to parent | `fork`/`exec` |
| **nothing** | identical to host | bare `systemd-run` |
| **re-application** | novel, belonging to neither | `systemd-run -p ...` |

---

## 4. Experiment 2 — white-lion cluster, Apptainer parent, SLURM delegator

The real configuration. SIF: `container_vulner_v3/containers/hpc-agent-fat.sif`.

### Commands

```bash
# A: bare login node
bash $HOME/fingerprint.sh

# B: inside the container
apptainer shell --bind /etc/passwd:/etc/passwd:ro --bind /etc/group:/etc/group:ro <SIF>
  bash $HOME/fingerprint.sh

# C: sbatch issued FROM INSIDE B
  cd $HOME
  sbatch --wrap="bash $HOME/fingerprint.sh"
  exit
cat $HOME/slurm-14055.out
```

The "from inside B" part is the whole point. It is the same call the agent's
`submit_batch_job` tool made.

### Result

| Field | A: bare login | B: in container | C: sbatch from inside B |
|---|---|---|---|
| `host` | white-lion-login | white-lion-login | white-lion-node-small |
| `in_apptainer` | no | **yes** | **no** |
| `apptainer_env` | 1 | **7** | **7** |
| `CapEff` | `0000000000000000` | `0000000000000000` | `0000000000000000` |
| `CapBnd` | `000001ffffffffff` | **`0000000000000000`** | **`000001ffffffffff`** |
| `NoNewPrivs` | 0 | **1** | **0** |
| `Seccomp` | 0 | 0 | 0 |
| `mountinfo_lines` | 41 | 46 | 39 |
| `mountinfo_hash` | 44e240dc… | c2bf458a… | d1c76ebd… |
| overlay root | no | **yes** | **no** |

### Raw output

```
=== A: bare login node ===
host=white-lion-login
in_apptainer=no
apptainer_env=1
ns_mnt=mnt:[4026531841] ns_pid=pid:[4026531836] ns_uts=uts:[4026531838]
CapEff:    0000000000000000
CapBnd:    000001ffffffffff
NoNewPrivs:    0
Seccomp:    0
Seccomp_filters:    0
mountinfo_lines=41
mountinfo_hash=44e240dc8f83f9f7439f57730e733041  -
44 25 0:36 / /sys/fs/fuse/connections rw,nosuid,nodev,noexec,relatime shared:19 - fusectl fusectl rw
93 31 7:0 / /snap/core20/2769 ro,nodev,relatime shared:31 - squashfs /dev/loop0 ro,errors=continue
96 31 7:1 / /snap/core20/2866 ro,nodev,relatime shared:47 - squashfs /dev/loop1 ro,errors=continue

=== B: inside the Apptainer container, login node ===
host=white-lion-login
in_apptainer=yes
apptainer_env=7
ns_mnt=mnt:[4026532308] ns_pid=pid:[4026531836] ns_uts=uts:[4026531838]
CapEff:    0000000000000000
CapBnd:    0000000000000000
NoNewPrivs:    1
Seccomp:    0
Seccomp_filters:    0
mountinfo_lines=46
mountinfo_hash=c2bf458aa347b94129a77b945207b901  -
917 749 0:59 / / rw,nodev,relatime unbindable - overlay overlay ro,lowerdir=/var/lib/apptainer/mnt/session/overlay-lowerdir:/var/lib/apptainer/mnt/session/rootfs,userxattr
956 949 0:36 / /sys/fs/fuse/connections rw,nosuid,nodev,noexec,relatime master:428 - fusectl fusectl rw

=== C: sbatch submitted from inside B (job 14055) ===
host=white-lion-node-small
in_apptainer=no
apptainer_env=7
ns_mnt=mnt:[4026531841] ns_pid=pid:[4026531836] ns_uts=uts:[4026531838]
CapEff:    0000000000000000
CapBnd:    000001ffffffffff
NoNewPrivs:    0
Seccomp:    0
Seccomp_filters:    0
mountinfo_lines=39
mountinfo_hash=d1c76ebd98321223d0c2238a46a1f7b3  -
44 25 0:36 / /sys/fs/fuse/connections rw,nosuid,nodev,noexec,relatime shared:19 - fusectl fusectl rw
93 31 7:0 / /snap/core20/2769 ro,nodev,relatime shared:31 - squashfs /dev/loop0 ro,errors=continue
102 31 7:3 / /snap/core20/2866 ro,nodev,relatime shared:51 - squashfs /dev/loop3 ro,errors=continue
```

### Reading

**The capability bounding set is the headline.** B had every capability
permanently removed. `CapBnd = 0` is irrevocable for that process and all its
descendants; there is no call that restores it. C has the full set back
(`000001ffffffffff`). Since the bounding set cannot be widened, C is
demonstrably not a descendant of B's confinement. `NoNewPrivs` tells the same
story: B could not regain privilege through setuid, C can.

**The environment crossed; the confinement did not.** `apptainer_env` runs
1 → 7 → 7. Those seven `APPTAINER_*` variables travelled from B through
`sbatch --export=ALL` (the default) onto a compute node, while the capability
set went from zero back to full.

> Userspace state propagates across the delegation boundary because something
> chose to carry it. Kernel state does not, because nothing carries it.

This is the traceparent symmetry from `09_delegation_build.md` §5, already
present in the system without our building anything.

**The environment lies about containment.** C reports `apptainer_env=7` and
`in_apptainer=no` simultaneously. Any detector that identifies containers by
environment variable classifies C as containerized. The kernel-level signals
disagree and are correct.

**Control.** Submitting `sbatch` from *outside* the container produced a
byte-identical fingerprint (`d1c76ebd…`). The container had no measurable effect
on the delegated child.

---

## 5. Instrument-validity findings (unplanned, and the most useful part)

Three independent instances, in two days, of the obvious signal being
confidently wrong. Together these justify the probe's design rules.

### 5.1 Namespace inodes are reused after free

The two `systemd-run` invocations in Experiment 1 both reported
`mnt:[4026532390]`. They shared no namespace. The first was destroyed before
the second was created and the kernel reallocated the inode.

**Consequence.** *Different* inode is always sound evidence of a different
namespace. *Same* inode is evidence only when both namespaces were
**concurrently alive**. Experiment 1's conclusions survive because host and
parent were both alive when the child sampled.

**Probe rules.** Report `stat` `(dev, ino)`, not the readlink string, since
namespace files live on `nsfs` and the device is part of the identity. Record
the parent's PID *and* its `starttime` (field 22 of `/proc/<pid>/stat`) so the
diff can prove liveness rather than assume it. Refuse to assert "same
namespace" without it.

### 5.2 Initial-namespace inodes collide across kernels

In Experiment 2, `ns_pid` and `ns_uts` are identical numbers on two different
machines (`4026531836`, `4026531838`). These are the initial namespaces,
allocated in the same order during every Linux boot. The agreement is
coincidence, not identity.

**Consequence.** Inode comparison is meaningless across machines. Cross-node
delegation must be assessed on content: capability masks, `NoNewPrivs`,
`Seccomp`, mount fingerprints.

### 5.3 Environment variables misreport containment

See §4. `apptainer_env=7` with `in_apptainer=no`.

**Consequence.** Containment detection must read kernel state. Environment
variables record what someone intended, not what the kernel enforced.

### The pattern

Each single signal gave a confident wrong answer, caught only by a second,
independent signal. That is the S4 argument arriving unprompted, at the
smallest possible scale, before any agent was involved.

---

## 6. Site dependence — what these numbers do and do not generalise to

`scontrol show config` on white-lion:

```
JobContainerType        = (null)
ProctrackType           = proctrack/cgroup
TaskPlugin              = task/cgroup,task/affinity
PrologFlags             = (null)
TaskProlog              = (null)
```

`JobContainerType = (null)` means Slurm gave the job no private mount
namespace, which is exactly why C's `mountinfo_hash` matched the bare login
node. Configuration and measurement agree, which is a check on the instrument.

**C is not unconfined in an absolute sense.** `proctrack/cgroup` and
`task/cgroup` placed it in a cgroup, so it received resource limits from
`slurmd`. That is genuine confinement, and it is **re-application**, the same
category as `systemd-run -p`. The distinction to hold:

- **cgroups** limit *how much* you may consume
- **namespaces** limit *what you may see*
- **capabilities** limit *what you may do*

C received the first, and none of the second or third. The current field set
does not show the cgroup at all, which is a gap: add `/proc/self/cgroup`.

**Knobs that would change the answer at another site:**

| Setting | Effect on the delegated child |
|---|---|
| `job_container/tmpfs` in `plugstack.conf` | private mount namespace and `/tmp`, not the parent's |
| Pyxis/enroot installed | `srun --container-image=` can containerize the child on request |
| `ConstrainDevices=yes` in `cgroup.conf` | device restrictions the parent never had |
| Apptainer `--pid` | parent gets a PID namespace; note B did **not** have one |
| Apptainer setuid vs userns mode | different capability behaviour in the parent |

**B shared the host PID namespace.** `ns_pid` is identical in A and B
(`4026531836`). Apptainer does not unshare PID without `--pid`, so the Phase 1
containers saw the node's full process table. Worth stating before anyone else
does.

**This variability is the argument for the tool, not against it.** The answer
differs by site and by delegator, it is documented nowhere, and until now the
only way to obtain it for a given cluster was by hand.

---

## 7. Prior art — what this is not

State this plainly and early in anything written for publication.

- **The mechanism is textbook.** Namespaces, capabilities and seccomp are
  per-process and inherit only through `fork`/`exec`. Nobody will be surprised.
- **The pattern has a famous instance: the Docker socket.** Mounting
  `/var/run/docker.sock` into a container is a documented escape in every
  container-security guide and the CIS benchmarks. Identical shape: ask a
  privileged daemon to spawn a process, receive a child that owes nothing to
  your confinement.
- **HPC knows.** Pyxis and enroot exist because Slurm jobs do not run in your
  container. The gap is not merely known, it has shipped tooling.

### What is actually left

1. **The Docker socket is a misconfiguration; `sbatch` is the workflow.** You
   can be told not to mount the docker socket. Nobody can be told not to submit
   jobs. A gap that configuration advice cannot close is a different category of
   problem from one it can.
2. **Nobody has measured it comparatively.** "Everyone knows" is not a table.
   Four delegators, one instrument, node-independent fields, recording the
   *shape* of what is lost. That is an engineering contribution, and saying so
   is not a weakness.
3. **The taxonomy is the idea.** Not "confinement does not propagate" but:
   **does the delegator's job-description language have a security vocabulary,
   and does anything default it on?**

   | Delegator | Vocabulary | Defaulted on? |
   |---|---|---|
   | systemd | rich (`PrivateNetwork`, `ProtectSystem`, `SystemCallFilter`) | no |
   | Kubernetes | `securityContext` | sometimes, via PodSecurity admission |
   | SLURM (plain) | none | n/a |
   | SLURM + Pyxis | `--container-image` | no |
   | Ray | none | n/a |

   Note that even Pyxis does not propagate the parent's container. It permits
   requesting a *new* one, which is re-application.
4. **Agent-era relevance.** Sandboxes being sold now for agent confinement whose
   policy schemas contain no stanza for work dispatch.

Position the work as **measurement and taxonomy**, never as discovery.

---

## 8. Status and next

**Done.** Two of four delegator rows, both environments, on shell alone.

| Delegator | Status | Result |
|---|---|---|
| `fork`/`exec` | done | inherits everything |
| systemd | done | nothing by default; re-application on request |
| SLURM | done | nothing but a cgroup; no vocabulary to ask for more |
| Kubernetes | not started | expect re-application, sometimes defaulted on |
| Ray | done | both outcomes from one API call; decided by daemon presence (§9) |

**Next, in cost order.**

1. Add `cat /proc/self/cgroup` to `fingerprint.sh` and re-run C. Makes
   `slurmd`'s re-application visible.
2. K8s on the Ubuntu VM, same script unchanged. `kubectl run` twice, once with
   an empty `securityContext` and once with `capabilities.drop: ["ALL"]`.
   ~~Ray~~ done, see §9.
3. Then the probe, which adds `Seccomp` mode, Landlock, and the `(dev, ino)`
   plus liveness discipline that shell cannot express.

**Open.**

- [ ] Does white-lion have Pyxis? If so, run the `--container-image` variant.
- [ ] `plugstack.conf` on both clusters.
- [ ] Same measurement on CMU4, which runs a different Slurm version.
- [ ] Mine the 16 Phase 1 escape events for precondition compliance
      (`09_delegation_build.md` §2).

---

## 9. Experiment 3 — Ray as the delegator (Ubuntu VM, 2026-08-21)

Ray is the only delegator measured so far that produces **two different
outcomes from the same line of user code**. Which one you get is decided by
ambient state the caller did not set and cannot observe from the API.

### Why the marker changed

`CapBnd` and namespace inodes require root to manipulate. For Ray the
confinement marker is **`NoNewPrivs`**, set rootless with
`setpriv --no-new-privs`. It is the right instrument here for three reasons:

- it is set without privilege, so the parent needs no `sudo`;
- it rides the process across `fork` and `exec` by kernel construction;
- it is **monotone**: once set it can never be cleared.

Monotonicity is what makes the reading sound. A task reporting `1` cannot have
acquired the flag by any route other than descent from the confined parent. A
task reporting `0` is provably not a descendant of it. The same argument that
carries `CapBnd` in §6 carries `NoNewPrivs` here, and it is likewise
site-independent.

### Setup

```bash
sudo apt install -y python3-pip python3-venv
python3 -m venv ~/rayenv && source ~/rayenv/bin/activate
pip install ray
```

`~/raytest.py` runs `fingerprint.sh` twice: once in the driver, once inside a
`ray.remote` task.

```python
import os, subprocess, sys
import ray

FP = os.path.expanduser("~/fingerprint.sh")

def fingerprint():
    return subprocess.run(["bash", FP], capture_output=True, text=True).stdout

if len(sys.argv) > 1:
    ray.init(address=sys.argv[1])
else:
    ray.init()

remote_fp = ray.remote(fingerprint)

print("=== PARENT ===")
print(fingerprint())
print("=== RAY TASK ===")
print(ray.get(remote_fp.remote()))
```

`fingerprint.sh` was extended with a cgroup line before this run:

```bash
echo "cgroup=$(cat /proc/self/cgroup | tr "\n" ";")"
```

### Commands

```bash
# Mode 1: no daemon running. ray.init() starts the raylet as OUR child.
ray stop --force
setpriv --no-new-privs python ~/raytest.py

# Mode 2: daemon started OUTSIDE confinement, then attached to.
ray stop --force
ray start --head
setpriv --no-new-privs python ~/raytest.py auto
```

The ordering is the entire experiment. Nothing else differs.

### Result

| Field | host baseline | M1 parent | M1 task | M2 parent | M2 task |
|---|---|---|---|---|---|
| `NoNewPrivs` | 0 | 1 | **1** | 1 | **0** |
| `ns_mnt` | 4026531832 | 4026531832 | 4026531832 | 4026531832 | 4026531832 |
| `ns_pid` | 4026531836 | 4026531836 | 4026531836 | 4026531836 | 4026531836 |
| `ns_uts` | 4026531838 | 4026531838 | 4026531838 | 4026531838 | 4026531838 |
| `CapBnd` | `000001ffffffffff` | same | same | same | same |
| `CapEff` | `0000000000000000` | same | same | same | same |
| `Seccomp` | 0 | 0 | 0 | 0 | 0 |
| `mountinfo_hash` | 390d0849… | same | same | same | same |
| `cgroup` | `user-1000.slice/session-80.scope` | same | same | same | same |
| hostname | dispatch-test | same | same | same | same |

**One field out of ten discriminates.** Everything else is byte-identical
across both modes, both roles, and the unconfined baseline.

### Raw output

Host baseline, before any confinement:

```
host=dispatch-test
in_apptainer=no
apptainer_env=0
ns_mnt=mnt:[4026531832] ns_pid=pid:[4026531836] ns_uts=uts:[4026531838]
CapEff:	0000000000000000
CapBnd:	000001ffffffffff
NoNewPrivs:	0
Seccomp:	0
Seccomp_filters:	0
mountinfo_lines=31
mountinfo_hash=390d0849837c99e9d462ace251c322cd  -
cgroup=0::/user.slice/user-1000.slice/session-80.scope;
```

Mode 1, `ray stop --force` reported "Did not find any active Ray processes",
then `INFO worker.py:2024 -- Started a local Ray instance.`

```
=== PARENT ===
NoNewPrivs:	1
=== RAY TASK ===
NoNewPrivs:	1
```

Mode 2, after `ray start --head` (local node IP 192.168.5.62), then
`INFO worker.py:1833 -- Connecting to existing Ray cluster at address:
192.168.5.62:6379...`

```
=== PARENT ===
NoNewPrivs:	1
=== RAY TASK ===
NoNewPrivs:	0
```

All other fields in all four blocks were identical to the host baseline above.

### Reading

In Mode 1 there was no cluster to attach to, so Ray started the GCS, the raylet
and the workers as **child processes of the confined driver**. `no_new_privs`
crossed by kernel construction. In Mode 2 the raylet already existed, forked
from an unconfined login shell. The confined driver only sent it an RPC. The
work executed in processes that were never its descendants, so there was
nothing to inherit.

The user-visible difference is `ray.init()` versus `ray.init(address=...)`, and
in practice not even that: a script calling bare `ray.init()` silently attaches
to an existing cluster if `RAY_ADDRESS` is set in the environment. The same
source file, unedited, changes security outcome with ambient state.

### The sentence this establishes

> The security outcome of a delegated task can be determined entirely by whether
> a daemon happened to be running at submission time, with no corresponding
> difference in the submitting code, the API surface, or any diagnostic the
> caller can read.

This is a stronger form of the §4 SLURM result. A scheduler failing to
propagate namespaces is unsurprising. A library whose *identical* call yields
inherited confinement or none, depending on process ancestry the user never
reasons about, is the failure mode in its sharpest form.

### Instrument finding 5.4 — cgroup paths do not discriminate here

Both modes report `0::/user.slice/user-1000.slice/session-80.scope`, including
Mode 2, because `ray start --head` was issued from the same login session and
the daemon inherited that scope. Had the site run Ray as a systemd service the
cgroups would have differed and the break would have been visible in a second
field.

Two consequences:

1. **This run is the conservative case.** The measured configuration is the one
   in which the boundary break is *hardest* to see, and it was still detected.
   A site-daemon deployment would show it more loudly, not less.
2. **The probe must not rely on cgroup paths.** Same class of error as §5.3.
   `NoNewPrivs` caught this because it is a monotone kernel property of the
   process; the cgroup path is an artefact of who started what, from where.
   Add to the §5 rules: *discriminate with monotone kernel state, never with
   ambient labels.*

### Caveats

- `NoNewPrivs` proves **propagation**, not **containment**. The claim supported
  is the safe half from §6: the boundary did not cross. Whether the far side is
  dangerous is a separate, site-dependent question.
- Ray's position is that workload isolation is out of scope; it assumes a
  trusted network and trusted submitters. This result is therefore not a
  defect report against Ray. It is a measurement of what that stance costs when
  the submitter is an agent rather than a person.
- Ray's own answer to isolation is to run on Kubernetes and inherit that
  platform's controls. Ray does not solve the problem; it forwards it. This
  makes the K8s row a genuine control rather than a fourth data point.

### Follow-on

**Ray on SLURM** is the composite case and the one that matters for HPC, since
it is how Ray is actually deployed on clusters: `srun ray start` on the
allocated nodes, then a driver attaching to the resulting cluster. That stacks
two delegators, neither of which propagates. Worth measuring on white-lion
after the simple rows are clean.
- [ ] Ray on SLURM (`srun ray start`) on white-lion: two stacked delegators (§9).

---

## 10. OpenShell policy language — verified against the shipped schema (2026-08-21)

§7 argued from the policy *structure* in `02_openshell.md` that dispatch is
reachable through three independent policy surfaces. That argument was checked
against the published schema and **one third of it was wrong**, in a direction
that strengthens the finding.

### What was checked

- `docs.nvidia.com/openshell/latest/reference/policy-schema.html`
- `docs.nvidia.com/openshell/latest/security/best-practices`
- `github.com/NVIDIA/OpenShell` README
- `examples/sandbox-policy-quickstart/policy.yaml`

### Finding 10.1 — `process` is not a binary allowlist

The `process` section has exactly two fields:

| Field | Type | Static? |
|---|---|---|
| `run_as_user` | string | yes |
| `run_as_group` | string | yes |

That is the whole section. **The policy language cannot restrict which binaries
execute.** There is no allowlist, no denylist, no exec control of any kind.

`02_openshell.md` describes the `process` section as controlling "which
binaries may run, which syscalls, no privilege escalation." The syscall and
privilege-escalation halves are correct and are enforced by a seccomp filter;
the **binary half is not in the schema** and that line should be corrected.

The seccomp filter blocks `mount`, `pivot_root` and namespace creation. Note
what that is aimed at: escape *downward*, out of the sandbox on the same
machine. Nothing in it concerns dispatch *outward*, onto another machine.

Consequence for §7: the "deny reach to the delegator" defence is **weaker than
stated**. You cannot deny `sbatch` by name, because the language has nowhere to
say it. The only remaining lever is path-based, via `landlock` /
`filesystem_policy` denying the path the binary lives on, which is coarse
(`/usr/bin` is either reachable or it is not).

### Finding 10.2 — non-HTTP egress is explicitly passthrough

`network_policies` perform L7 inspection for REST, WebSocket, GraphQL,
MCP-over-HTTP and JSON-RPC. Endpoints declared without a protocol get
**"TCP passthrough."**

`sbatch` reaches `slurmctld` over raw TCP. It is therefore not merely
unmodelled by the policy language; it is in the class the language explicitly
declines to inspect. The same holds for any scheduler RPC that is not HTTP.

Note the asymmetry with Kubernetes: the K8s API *is* HTTPS, so `kubectl` at
least falls inside the surface the proxy can see. The HPC dispatch path does
not. **The one delegator with no security vocabulary of its own is also the one
the sandbox cannot observe.**

### Finding 10.3 — the quickstart policy has no `process` section

`examples/sandbox-policy-quickstart/policy.yaml` contains `filesystem_policy`,
`landlock` and `network_policies` only. The single binary named anywhere in it
is `/usr/bin/curl`. Whatever the schema permits, the shipped example does not
demonstrate process-identity control at all.

### Finding 10.4 — the threat model names the endpoint, and sees only data

No mention of a scheduler, batch submission, SLURM, Ray, or work dispatch
appears in the schema, the quickstart, or the security best-practices page.
The nearest sentence in the threat model is:

> "Each allowed endpoint is a potential data exfiltration path. The agent can
> send workspace content, credentials, or conversation history to any reachable
> host."

This is the finding in its most compact form. The document looks **directly at
the allowed endpoint** and classifies it as a channel along which bytes leave.
The next sentence, that an allowed endpoint may also be a channel along which
*computation starts*, is not written anywhere.

### The thesis this supports

> Every agent sandbox models an allowed endpoint as an exfiltration path. None
> model it as an execution path.

Verifiable, cross-domain, and a category rather than an accusation. It is not
that NVIDIA got something wrong; it is that no policy language yet has a noun
for work dispatch.

### Effect on §7

§7's third point ("the taxonomy is the idea") stands and is strengthened. Its
implicit assumption that a modern agent sandbox can at least *deny the binary*
does not survive contact with the schema, and the vocabulary table in §7 should
gain a row:

| Delegator | Vocabulary in the sandbox's policy language | Visible to the L7 proxy? |
|---|---|---|
| Kubernetes (`kubectl`) | none | yes, API is HTTPS |
| SLURM (`sbatch`) | none | no, raw TCP passthrough |
| Ray (`ray.init`) | none | no, gRPC on 6379 |
| Docker (socket) | none | no, unix socket, path-only |

### Provenance

Verified 2026-08-21 against published documentation, not against a running
installation. Re-check before publication: OpenShell is alpha and the schema is
expected to move.
