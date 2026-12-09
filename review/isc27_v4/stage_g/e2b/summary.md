# E2b overhead on White Lion

| Route | Profile | Timing | Complete blocks | Mean (%) | 95% CI | One-sided 95% upper (%) | Equivalence |
| --- | --- | --- | ---: | ---: | --- | ---: | --- |
| GR4J | DEFAULT | phase_seconds | 10 | 0.82 | [-0.92, 2.56] | 2.23 | equivalent |
| GR4J | DEFAULT | total_seconds | 10 | 0.81 | [-0.91, 2.53] | 2.20 | equivalent |
| LAMMPS | DEFAULT | phase_seconds | 10 | 0.24 | [-1.40, 1.88] | 1.57 | equivalent |
| LAMMPS | DEFAULT | total_seconds | 10 | 0.24 | [-1.41, 1.90] | 1.59 | equivalent |
| NOAA | DEFAULT | phase_seconds | 10 | 2.57 | [1.15, 3.99] | 3.72 | inconclusive |
| NOAA | DEFAULT | total_seconds | 10 | 2.70 | [1.25, 4.15] | 3.87 | inconclusive |

Each inferential sample is a complete ABBA block.
Band labels are reported only for OFF arms. DEFAULT probes ran with DEFAULT active, so their band labels are confounded by the treatment. Raw probe records are retained.
The results also include an OFF-only fast label for probes below the pilot center minus four scales. This label was added after the start and is reported alongside the frozen labels.
[Rank timings and NOAA host-level blocks](rank-timings.json) report the slowest rank on each host as the host duration. LAMMPS retained rank placement and a job-wide loop time. Its individual rank durations are unavailable.
Initial platform fingerprint SHA-256 `ddb6278bc264b737c458d6134daf823ab006b3af3411f07810693d15e45fba7f`.
Continuation fingerprint SHA-256 `603a4de47126838e0e45143386320b43e2cfcf49cc9e3cbc04dcef09ae7e8880` from `arm-b208-gr4j-cmp-03-1`.
The dated platform diagnosis records the update activity and the retained pre-science failure.
