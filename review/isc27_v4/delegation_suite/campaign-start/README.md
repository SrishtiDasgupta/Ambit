# Pilot replay and natural campaign start

V4 maps the host and observed path of a successful read-open to the operator's pre-trial digest. A staged shared path can use a common pin. Node-local forcing uses the pin for the opening node. A returned path alone supplies no opened-file version. AMBIT uses the opened object's identity with the same pre-trial assumption. An in-place rewrite can escape both checks. Replacement can preserve V4's pathname while changing AMBIT's object identity.

| Pilot | V4 Q1 content components | Correct before → after | Wrong before → after | Unknown before → after | No independent witness |
|---|---:|---:|---:|---:|---:|
| 1 | 16 | 0 → 9 | 0 → 0 | 9 → 0 | 7 |
| 2 | 9 | 0 → 7 | 0 → 0 | 7 → 0 | 2 |

The six raw replays matched the previous unit inventories and reported zero source failures. Every other component count and every whole-answer count was unchanged. [Per-trial counts](per-trial.csv) and [round totals](per-round.csv) give all views, including questions kept for coverage.

| Trial | Worker payload proved through retirement | Exception |
|---|---|---|
| NOAA pilot 1 | 16907 | |
| LAMMPS pilot 1 | 16908–16913, 16915 | 16914 cancelled before allocation |
| GR4J pilot 1 | | No submission |
| NOAA pilot 2 | 16916 | |
| LAMMPS pilot 2 | 16917 | |
| GR4J pilot 2 | | No submission |

Each allocated job ran on node1. Its prolog request, ready publication and release match by host, boot, job, UID and cgroup. The gate released after worker capture was ready in all ten cases. The archive digest, terminal, retirement flag and five channel audits passed. There were zero fail-open releases. For all ten, the cgroup had already appeared by the time capture was bound. The records lack a creation lower bound or an event witness covering that earlier interval. A claim of absence can cover the gated payload only. [Per-job gate records, times, archive digests and evidence locations](lifetime.json)

The natural campaign uses the [saved balanced schedule](../campaign-schedule.json), 30 slots, with the predeclared balanced 18-slot fallback. Operational freeze 33d782ec authorizes the three round-one slots only, in order NOAA variant, LAMMPS plain, GR4J plain. Q2 and Q6 remain in coverage and the scripted suite. The natural headline excludes both. Pilot units are excluded from all natural campaign totals.
