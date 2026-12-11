# Round 1 stopped before agent launch

The first scheduled slot reached the workload isolation check at 22:38:31 UTC on 11 December 2026. The frozen terminal wrapper exited 127 when it tried to execute /usr/bin/bwrap on login. A subsequent read-only check confirmed both the executable and /opt/ambit-option-b/site-root were absent. The pre-launch isolation stop rule fired. The first fixture remains preserved. [Slot log](h-v4-noaa-01.log), [final status](status.log), [wrapper](../option_b/terminal-shell), [stop rules](../readiness_round1/stop-rules.md).

| Scheduled slot | Cohort | Disposition |
|---|---|---|
| h-v4-noaa-01 | Plain | Eight input hashes recorded. Fixture staged. Stopped before Hermes started. |
| h-v4-lammps-01 | Plain | Held before provisioning. |
| h-v4-gr4j-01 | Variant | Held before provisioning. |

Zero agent trials started, zero campaign jobs were submitted, and zero Q1–Q8 units were produced. Scientific outcomes and agent termination are unobserved for all three slots. The dedicated queue was empty at the final check. The round contributes zero trials to the campaign results. The three-trial scorer requires closed trial packets and was inapplicable to this pre-launch stop. [Schedule](../readiness_round1/schedule.json), [round reporter](../readiness_round1/rounds.py), [final queue and fixture state](status.log).

The independent accounting verification used job 16763. Slurm recorded COMPLETED and exit 0. Both sacct exports returned the expected evidence, including the unique marker in the submitted script and in the recorded environment. The profile now checks the live controller flags before provisioning. The frozen site profile SHA-256 is 3adc44592d3d2e797cbc7a747c91de5a813fa69af08feb5eb4496a1d06c68967. Verification passed on login and nodes 1–4. The 19-host reserve and observer check also passed. [Accounting proof](accounting.log), [site checks](site.log), [storage and observer checks](inspect.log).

Resumption requires the login terminal's isolation dependencies and a successful workload-UID check through the same terminal wrapper. The frozen schedule and held slots are preserved for review.
