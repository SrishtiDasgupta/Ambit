#!/bin/bash
set -eo pipefail
. /usr/share/lmod/lmod/init/bash
module use /opt/site/modules
module load gr4j
srun --mpi=none --exact --cpu-bind=cores -N1 -n1 -c "$SLURM_CPUS_PER_TASK" python3 ../sweep.py "$1"
