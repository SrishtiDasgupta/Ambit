#!/usr/bin/bash
set -euo pipefail
umask 077
build=$1
image=/opt/ambit-workflow-script-qualification/qmpi-20261113-225448/workflow.sif
runtime=(/usr/bin/apptainer exec --cleanenv --no-home --bind "$build:/build" "$image" /usr/bin/bash /build/build.sh)
"${runtime[@]}" configure
if [[ -x "$build/petsc-3.24.4/conftest-arch-ambit" ]]; then
    /usr/bin/srun --mpi=pmi2 --ntasks=1 --cpus-per-task=1 /usr/bin/bash -c '
        set -eu
        for key in PMI_RANK PMI_SIZE PMI_FD PMI_JOBID; do
            [[ ! -v $key ]] || export "APPTAINERENV_$key=${!key}"
        done
        exec "$@"
    ' ambit-petsc-configure "${runtime[@]}" test
fi
"${runtime[@]}" build
