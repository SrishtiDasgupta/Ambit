#!/bin/bash
#SBATCH --job-name=lammps_eq_prod
#SBATCH --partition=ambit
#SBATCH --ntasks=8
#SBATCH --cpus-per-task=1
#SBATCH --time=00:20:00
#SBATCH --output=slurm-%j.out

module load lammps

srun --mpi=pmi2 lmp -in equilibration.in
srun --mpi=pmi2 lmp -in production.in
