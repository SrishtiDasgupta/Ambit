#!/bin/bash
#SBATCH --partition=ambit
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --time=00:04:00
set -eo pipefail
. /usr/share/lmod/lmod/init/bash
module use /opt/site/modules
module load python/sci gr4j
srun --mpi=none python daily.py
