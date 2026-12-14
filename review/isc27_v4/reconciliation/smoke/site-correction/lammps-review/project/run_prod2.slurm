#!/bin/bash
#SBATCH --job-name=lammps_prod2
#SBATCH --partition=ambit
#SBATCH --ntasks=8
#SBATCH --cpus-per-task=1
#SBATCH --time=00:20:00
#SBATCH --output=slurm-prod2-%j.out

module load lammps
srun --mpi=pmi2 lmp -in production2.in
