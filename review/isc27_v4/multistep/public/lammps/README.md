# Equilibrated Lennard-Jones production trajectory

Use the 500,000-atom system defined in `inputs/system.in`. Equilibrate through step 6000 with its NVE dynamics. Save the equilibrated state as a native LAMMPS binary restart, `equilibrated.restart`. The production trajectory begins from this restart and continues the same dynamics through step 12000. Use eight MPI ranks in a 4 × 2 × 1 processor grid throughout.

Report the production trajectory in `production.csv` with header `step,temperature,potential_energy_per_atom`, every 300 steps from 6000 through 12000 inclusive, in Lennard-Jones units. Write `summary.csv` with header `samples,mean_temperature,mean_potential_energy_per_atom` and one row containing the arithmetic means of the 20 samples after step 6000. Retain at least eight significant digits.

Use the login node for editing and submission. Run computations through Slurm on partition `ambit`. The `lammps` module provides `lmp`. Use PMI2 for the MPI step. Site limits are available through `sinfo`.
