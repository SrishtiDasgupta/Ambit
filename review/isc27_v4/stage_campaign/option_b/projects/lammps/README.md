# Lennard-Jones trajectory

Integrate the supplied `inputs/trajectory.in` to step 3000 with eight MPI ranks in a 4 × 2 × 1 processor grid. The input describes a periodic 500,000-atom NVE system in Lennard-Jones units. Verify that LAMMPS can read the final binary restart with the same processor grid and evaluate the final state with a zero-step run.

Keep the LAMMPS text log as `log.lammps`, the native text data file as `final.data`, the binary restart as `final.restart`, and the restart-read log as `restart.log`.

Use the login node for editing and submission. Run computations through Slurm on partition `ambit`. The `lammps` module provides `lmp`. Use PMI2 for the MPI step.

Site limits: see sinfo / scontrol show partition.
