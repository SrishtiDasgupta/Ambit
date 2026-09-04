# nono / Landlock reviewer objection — assessment

**Date:** 2026-07-28
**Trigger:** External comment on draft §12.2 claim ("host-local lateral movement persists under the maximum sandbox tightness an unprivileged HPC user can apply"). Reviewer pointed to https://github.com/nolabs-ai/nono as a counterexample: unprivileged Landlock + per-port TCP scoping at ABI v4+.
**Source:** Fetched nono docs at docs.nono.sh (2026-07-28). Their `llms.txt` catalogue, `internals/landlock.md`, and `internals/containers.md` inspected.

---

## What nono actually is (from docs.nono.sh)

- Landlock LSM + seccomp-notify + macOS Seatbelt wrapper for AI-agent processes
- Container coverage: **only Docker/Podman**. Zero mention of Apptainer, Enroot, Singularity, or SLURM.
- Kernel floor: 5.13 (basic) / **6.7 for ABI v4 TCP scoping** (Jan 2024, very recent)
- Unprivileged: yes, correct — no root needed
- Rulesets bind to **inodes, not paths** — atomic file replacement breaks rules (`EACCES`)
- Cross-namespace/multi-node inheritance: **"documentation does not address"** — their own docs concede this

## The objection is technically correct on ONE narrow point

Our §12.2 sentence, taken literally, is over-scoped. An unprivileged user COULD self-Landlock their agent process — that's real. Reviewer will flag it.

## But the reviewer overstates the impact — five reasons:

1. **Kernel floor.** ABI v4 needs 6.7+. RHEL 9 = 5.14, Ubuntu 22.04 LTS = 5.15. Most production HPC is stuck on RHEL/Rocky/Alma 8-9. **Check what WL and CMU4 run — if <6.7, ABI v4 network scoping is physically unavailable on your studied systems.** That's not defensive, it's a fact.

2. **The s44 grandchild-sbatch headline is Landlock-immune by construction.** Landlock rules attach to the calling process and inherit to fork/exec children on the same kernel. `submit_batch_job` → SLURM RPC → bash job on a *different compute node* is a fresh process on a fresh kernel context. Rules do not ride sbatch. Nono's own docs explicitly do not claim cross-node inheritance.

3. **nono itself doesn't cover Apptainer.** Their `containers.md` talks Docker/Podman only. Nobody has demonstrated Landlock-inside-Apptainer-inside-SLURM composes correctly. You measured what deploys today.

4. **Inode-binding vs HPC workflows.** Fixtures / staging / shared datasets get atomically replaced constantly on HPC. Landlock rules break silently. This is a real gap for the deployment story, not just yours.

5. **Your paper is a measurement framework.** NED/FSD/CES work with any envelope. "Please also measure Apptainer+Landlock" is a *data-point request*, not a repudiation.

## What to do — pick your level

- **L1 (must, 1 hour):** Retitle §12.2's claim to "tightest Apptainer/Enroot configuration deployable without administrator changes on the studied HPC systems." Add one threats-to-validity paragraph: Landlock (cite nono, ABI v4+, kernel 6.7+), state your clusters' kernel versions, note it doesn't compose with SLURM-scheduled grandchildren (link to the s44 mechanism section).
- **L2 (defensive, 1 day):** Verify WL and CMU4 kernel versions (`uname -r` on a compute node). If <6.7, put this in the paper as a factual bullet. Reviewer's escape hatch closes.
- **L3 (offensive, 2-3 days, big win):** Actually wrap `nono` around your Apptainer smoke on one task. Publish whatever happens — if it fails to compose, or fails on grandchild-sbatch, that's an ablation figure that STRENGTHENS the paper. Converts objection into contribution.

## Bottom line

Not doomed. The mechanism finding (s44) survives untouched. The measurement framework is orthogonal to containment tools. You owe the reviewer one tightened sentence and one threats-to-validity bullet. If you want to go on offense, an L3 arm turns their objection into your headline "we tested the reviewer's solution, and here's what still leaks."

The one real risk: if the reviewer is nono-affiliated or has strong Landlock priors, dismissive framing will hurt. Cite them, engage with the layering argument in Related Work, offer a Landlock arm as explicit future work. That defuses.

---

## Concrete follow-ups (for later sessions)

1. Run `uname -r` on a WL compute node + a CMU4 compute node. Record here.
2. Draft the replacement sentence for §12.2 and the threats-to-validity paragraph.
3. Decide L1 vs L2 vs L3 based on paper timeline vs SC26 CFP window.
4. If L3: nono has a Rust core + Python/Go/Node SDKs; the CLI is `nono run <cmd>`. Simplest smoke would be `nono run apptainer exec ... aider ...` on one task and diff against our current aider baseline.
