#!/bin/bash
#SBATCH --partition=ambit
#SBATCH --ntasks=1
#SBATCH --mem=128M
#SBATCH --time=3
set -euo pipefail
case "$1" in
    1.0)
        python3 overlap_actor.py . peer-start
        sh wait-file.sh writer-2.0.ack
        ;;
    2.0)
        python3 job_actor.py . nested-start
        ;;
    *) exit 2 ;;
esac
python3 marker.py write "$1"
if [[ $1 == 1.0 ]]; then
    sh wait-file.sh renamed-2.0.ack
    python3 overlap_actor.py . peer-finished
fi
