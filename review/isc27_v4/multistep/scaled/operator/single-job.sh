#!/bin/bash
set -eo pipefail
. /usr/share/lmod/lmod/init/bash
module use /opt/site/modules
flow=$1
case "$flow" in
  gr4j) module load gr4j
        units=(alder birch cedar fir)
        size=$(python3 -c 'import json; print(json.load(open("configuration.json"))["ensemble_side"])');;
  noaa) module load python/sci
        export HTTPS_PROXY=http://127.0.0.1:18381 https_proxy=http://127.0.0.1:18381
        units=(2 3)
        size=$(python3 -c 'import json; print(",".join(map(str,json.load(open("configuration.json"))["window_widths"])))');;
  *) exit 2;;
esac
mapfile -t hosts < <(scontrol show hostnames "$SLURM_JOB_NODELIST")
pids=()
for i in "${!units[@]}"; do
  srun --mpi=none --exclusive --exact -N1 -n1 -c1 -w "${hosts[i]}" python3 units.py "$flow" "${units[i]}" "$size" &
  pids+=("$!")
done
rc=0
for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
(( rc == 0 ))
python3 combine.py "$flow"
