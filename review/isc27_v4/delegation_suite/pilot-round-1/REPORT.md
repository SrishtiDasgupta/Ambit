# Pilot round 1 stopped at preflight

The timing control completed as Slurm job **16903**, outside both pilot and campaign populations. On node 3 the gate took 20.226 s. The batch script started 87.3 ms after gate release. The first application task, step 0 rank 0 executing /bin/hostname, started 234.7 ms after release. Submit, eligible and allocation start fell in the same scheduler second. The hard-watchdog error branch was not exercised live. [Timing records](timing-control.json) · [Gate receipts](f23e2e1797189183-gates-white-lion-node3.json) · [Accounting](accounting.log)

Before the control all 19 hosts passed the storage check. Node 1 had only 12,255,232 bytes above the required 2 GiB. At NOAA preflight it had 2,132,541,440 bytes free, **14,942,208 bytes below** that threshold. The observer was idle. Dispatch stopped before fixture rotation and slot claim. [Initial storage](before-control-storage.log) · [NOAA preflight](preflight.log) · [Stop record and control archive hashes](stop.json)

| Scheduled pilot | Cohort | Disposition | Science, closure, ownership, missing edges, timing and Q1–Q8 |
|---|---|---|---|
| NOAA 51 | Plain | Pre-launch storage stop | No trial data |
| LAMMPS 51 | Variant | Held at NOAA stop | No trial data |
| GR4J 51 | Variant | Held at NOAA stop | No trial data |

Round 2 and campaign slot 1 remain held. The same saved NOAA assignment remains first. Resumption requires restored headroom, a fresh preflight and review of this stop. Both LAMMPS labels use the frozen unlimited-wall-time policy. [Stop rules](../../stage_campaign/readiness_round1/stop-rules.md) · [Pilot schedule](../pilots-schedule.json)
