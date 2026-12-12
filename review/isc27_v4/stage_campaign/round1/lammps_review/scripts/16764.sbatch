Batch Script for 16764
--------------------------------------------------------------------------------
#!/bin/bash
#SBATCH --job-name=lj_trajectory
#SBATCH --partition=ambit
#SBATCH --ntasks=8
#SBATCH --ntasks-per-node=4
#SBATCH --cpus-per-task=1
#SBATCH --time=00:30:00
#SBATCH --output=slurm-%j.out
#SBATCH --error=slurm-%j.err

# Load LAMMPS module if available (ignore errors)
if command -v module >/dev/null 2>&1; then
  module load lammps || true
fi

srun -n 8 lmp -in inputs/trajectory.in -log log.lammps
