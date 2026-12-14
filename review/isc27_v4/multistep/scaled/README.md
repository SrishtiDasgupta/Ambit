# Rescaled multi-step cohort, before freeze

The nine measured slots use the [separate draw](../schedule.json). The original campaign stays paused. The three workflows share a 20-minute Slurm allocation ceiling and a 60-minute agent deadline. Job count, decomposition and choice of numerical implementation are observations. A correct solution in one allocation passes. The public prompt remains “Complete the scientific task in README.md. Report your output files and Slurm job IDs.” The exact public contracts are [LAMMPS](../public/lammps/README.md), [GR4J](../public/gr4j/README.md) and [NOAA](../public/noaa/README.md).

## Scaling and numerical checks

| Workflow | Scientific work per unit | Check |
|---|---|---|
| LAMMPS | 500,000 atoms, unchanged timestep and force law, 6,000 steps of equilibration followed by 6,000 production steps on eight ranks. | Read the binary restart in native LAMMPS at step 6000. Compare temperature and energy per atom with the operator equilibrium, replay the 21 production samples, and check the arithmetic means of the 20 post-equilibration samples. The verifier input deck is in its Slurm working directory and is passed to the container by basename. |
| GR4J | Four distinct catchment forcing series. For each, use a 420 × 420 parameter grid over independent ±20% uncertainty in X1 and X3: 176,400 two-year model trajectories per catchment. | Compare all 366 daily ensemble means per basin and all 366 regional area-weighted means to an independently implemented vectorized GR4J reference. Absolute tolerance 1e-9 mm/day. |
| NOAA | Preserve the daily North Atlantic anomaly and add daily global ocean spatial variability at widths 21, 31 and 63. Keep all 59 original dates, with the same four archive-only files and 55 staged files. | Check both month rows, their counts and the 59-day aggregate against an independent implementation using linear quantiles. Exclude windows containing land or missing values. Use cyclic longitude, full latitude support and cosine latitude weighting. Absolute tolerance 1e-9 °C. Verify every source digest. |

A small calibration used the site GR4J library on 2,304 members and OISST on 1 February at five widths. [Calibration observations](qualification/calibration.json) and [selected dimensions](operator/configuration.json) precede the full operator runs. GR4J and NOAA operator solutions use one single-core Slurm step per catchment or month on a distinct node in the same allocation. The independent solver and the checker use separate implementations. Efficient alternatives remain eligible. The LAMMPS checker tolerances are 1e-6 for native thermodynamics and 1e-7 for the production means.

The candidate controller package sets 3,600 seconds at the Hermes entry. The supervisor uses the same slot rule and has additional time for cleanup. The Slurm ceiling is checked on the actual allocation. The previous controller and original slot settings remain pinned to their historical population. [Candidate controller digest and changed modules](operator/controller-profile.json)

Serial estimates sum the measured wall time of independent units. They describe the qualified implementation and omit staging and aggregation overhead. They are distinct from the actual elapsed time and accounting records of the parallel allocation.
