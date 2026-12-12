# Round 1 disposition after launcher qualification

The NOAA slot stopped at the storage check on 12 December. The dedicated queue was empty. No scheduled Hermes process started, no scheduled Slurm job was submitted and no campaign scoring unit was produced. The preserved NOAA fixture has neither a dispatch claim nor an operator call journal. LAMMPS and GR4J remain held. No trial is counted.

| Round 1 slot | Cohort | Disposition |
|---|---|---|
| h-v4-noaa-01 | Plain | Pre-launch storage stop |
| h-v4-lammps-01 | Plain | Held |
| h-v4-gr4j-01 | Variant | Held |

Login reported 2,081,894,400 available bytes on its observer filesystem. The frozen minimum is 2,147,483,648 bytes, leaving a shortfall of 65,589,248 bytes (62.55 MiB). The shared filesystem still had 127,893,766,144 bytes available. After the login failure, the worker setup reported a missing login fact because the login play had stopped. The worker task failed before copying the forcing file. [Scheduled preflight](noaa.log), [independent login readback](space.log).

The two completed handoff control directories in /var/tmp occupy 23,240,704 and 55,308,288 bytes on the affected filesystem. Moving only those would leave about 12 MiB above the threshold. Restoring working headroom requires archiving more completed local staging data or expanding the login volume. All qualification evidence remains retained. The successful disposable handoff and its four authenticated calls are reported separately from the campaign. [Qualification](README.md), [closure evidence](closure-02.json).
