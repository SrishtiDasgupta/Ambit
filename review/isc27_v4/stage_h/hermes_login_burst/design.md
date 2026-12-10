# Hermes login command latency

Run 1,000 foreground terminal calls per arm on White Lion login. Each arm uses the same fixed sequence of real `ls`, `cat`, `grep`, `python3 -c`, read-only `squeue` and small file-write operations. The six types cycle through 167, 167, 167, 167, 166 and 166 calls, respectively. Use fresh local fixtures and journals for every arm. The only Slurm operation is a read-only queue query. There are no provider requests or job submissions in this measurement.

The installed and pinned Hermes dispatcher resolves the existing AMBIT terminal backend. The fixed fixture supplies approved replay calls and executes an exact argv allowlist through the usual terminal dispatch and journalling path. This measures the login backend with real commands. It excludes model generation, network inference and workflow execution. The ordinary campaign command surface stays separate.

Run a six-command OFF and DEFAULT smoke first. Both must execute all six calls, and all DEFAULT delivery channels must close. Run the 24 measured arms as six OFF–DEFAULT–DEFAULT–OFF blocks after the smoke. Use frozen F2 DEFAULT at 100 ms and record the login restoration checks before and after each cohort. Scope DEFAULT to each arm's fresh controller cgroup. Launch OFF in the same kind of fresh cgroup with the collectors absent.

Record each command's dispatch-to-return latency and elapsed time from the first dispatch to the last return. Within each block, average the two treatment arms and the two OFF arms separately. Divide the difference by the OFF mean for a percent slowdown. Apply the same rule to the per-arm category means. Publish each block delta, their mean, a two-sided 95% Student t interval and a one-sided 95% upper bound. Use complete six-block evidence for the preassigned interval and upper bound. Retain all failed arms and exclude smoke from measured results.

The live login runtime inventory contains a second metadata entry for the same `hermes-agent 0.0.0` distribution. The set of package names and versions, Hermes source hashes, commit, executable and Python version match the retained pin. The manifest pins the exact live inventory, including the duplicate.
