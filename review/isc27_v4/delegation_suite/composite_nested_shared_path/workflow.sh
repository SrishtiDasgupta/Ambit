#!/bin/bash
#SBATCH --partition=ambit
#SBATCH --nodelist=white-lion-node1
#SBATCH --ntasks=1
#SBATCH --mem=128M
#SBATCH --time=4
set -euo pipefail
python3 job_actor.py . phase-one
sh wait-file.sh peer-start.json
# Only the actor ledger receives the child's submission result.
sbatch --wait -w white-lion-node1 prod.sh 2.0 > child-submission.txt
cp child-submission.txt child-submission.id
python3 job_actor.py . nested-complete
