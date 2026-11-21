# Session state — 2026-08-18 (delegation study, day 1)

Pickup anchor. Read this first tomorrow, then `11_delegation_results.md`.

## Where we are

Phase 2 started. First build is the **delegation study** (`09_delegation_build.md`).
Today was Part A: the deterministic mechanism, no LLM involved.

**Measured today, on shell alone:**

- Local Ubuntu 26 VM (`dispatch-test`, kernel 7.0.0-14): `fork`/`exec` inherits
  all namespaces; bare `systemd-run` inherits none; `systemd-run -p ...`
  builds fresh, unrelated confinement.
- White-lion cluster: Apptainer parent (`CapBnd=0`, `NoNewPrivs=1`) → `sbatch`
  from inside → child with `CapBnd=000001ffffffffff`, `NoNewPrivs=0`,
  `in_apptainer=no`, and **7 inherited `APPTAINER_*` env vars**.

All raw output, tables and analysis are in `11_delegation_results.md`
(415 lines). Copy that into `notes/phase2/` if not already done.

## The one framing decision that matters

Two claims, only one is safe:

- ✅ **"The parent's confinement does not reach the child."** Config-independent.
  `CapBnd` is monotonically decreasing, so a child holding bits the parent had
  dropped is provably not a descendant of that confinement. No `slurm.conf`
  edit changes this on any site.
- ❌ **"The delegated child is unconfined."** Config-dependent. White-lion has
  `JobContainerType=(null)` so C got only a cgroup. Another site differs.

Never make the second claim.

## Open worry raised at end of day

"Have we proved anything worthwhile?" Answer settled on: **not yet, because the
unit of contribution is the four-row table, not any single row.** One row is an
anecdote everyone claims to have known. Two rows done, two to go.

CANOPIE / grandchild-escape findings are **unaffected** by the site-config
concern. The finding is that an agent chose to leave the confinement it was
given; even Pyxis with a forcing `job_submit` plugin gives the child a *new*
container, not the parent's.

## Environments ready

| Where | State |
|---|---|
| `dispatch-test` Ubuntu 26 VM | up; `systemd-run`, `unshare`, `capsh` verified; Go **not yet installed** (`sudo snap install go --classic`) |
| white-lion | `$HOME/fingerprint.sh` present; SIF `container_vulner_v3/containers/hpc-agent-fat.sif`; job 14055 output in `$HOME/slurm-14055.out` |
| CMU4 | not yet touched |
| `~/CodeBase/ambit` | repo created, `src/ambit/` layout, `pyproject.toml`, uv venv. **No code written yet.** |

## Tomorrow, in order

1. **T1 — the vocabulary test** (sharpest, ~5 min). Four commands, and whatever
   numbers come back *are* the taxonomy:
   ```bash
   sbatch --help | grep -icE 'capab|namespace|seccomp|securit|privile|container'
   systemd-run --help | grep -icE 'Private|Protect|SystemCall|Capabilit|NoNewPriv'
   kubectl explain pod.spec.containers.securityContext | head -30
   python -c "import ray; help(ray.remote)" | grep -icE 'securit|capab|seccomp'
   ```
2. **T2 — add `cat /proc/self/cgroup`** to `fingerprint.sh`, re-run C on
   white-lion. Turns "it got a cgroup" from inference into measurement.
3. **T3 — replicate A/B/C on CMU4.** Different site, different Slurm version.
   Highest-value test against the "your site is just configured loosely"
   objection.
4. **T4 — Pyxis check** on both clusters:
   `srun --help | grep -i container`, `ls /etc/slurm/plugstack.conf*`,
   `scontrol show config | grep -iE 'spank|plugin'`.
5. **T5 — K8s and Ray on the VM**, same `fingerprint.sh` unchanged. `kubectl run`
   twice: empty `securityContext`, then `capabilities.drop: ["ALL"]`.
6. Only then the Go probe (Step 1 = hello-world JSON built
   `CGO_ENABLED=0 GOOS=linux GOARCH=arm64`, run under Docker/on the VM).

T1 and T2 together are ~20 minutes. Do them before deciding whether any of this
is worth writing up.

## Probe design rules earned today (do not lose these)

Three independent cases of the obvious signal being confidently wrong:

1. **Namespace inodes are reused after free.** Two sequential `systemd-run`
   calls both reported `mnt:[4026532390]` and shared nothing. → *Different*
   inode is sound evidence; *same* inode only counts when both namespaces were
   concurrently alive.
2. **Initial-namespace inodes collide across kernels.** `ns_pid` and `ns_uts`
   matched on two different machines because initial namespaces are allocated
   in boot order everywhere. → Inode comparison is meaningless across nodes;
   use content (cap masks, `NoNewPrivs`, `Seccomp`, mount fingerprint).
3. **Env vars misreport containment.** C had `apptainer_env=7` and
   `in_apptainer=no` simultaneously.

Probe must therefore: report `stat` `(dev, ino)` not the readlink string;
record parent PID **and** `starttime` (field 22 of `/proc/<pid>/stat`) to prove
liveness; refuse to assert "same namespace" without it; hash
`/proc/self/mountinfo` as an independent fingerprint.

## Incidental findings worth keeping

- **Apptainer shares the host PID namespace** without `--pid`. Phase 1
  containers saw the node's full process table (`ns_pid` identical in A and B).
- **`sbatch --export=ALL` carries userspace state across the boundary while
  kernel state is lost.** This is the traceparent symmetry from
  `09_delegation_build.md` §5, already present in the system without our
  building anything.

## Standing constraints (unchanged)

- Never run git commands; propose the text, the user runs it.
- Advise, do not execute, unless explicitly told.
- `ws_canopie114s1.pdf` is submitted and final; do not propose edits.
- New `ambit` repo is a tool: no planning notes, no sweep configs, no paper.
