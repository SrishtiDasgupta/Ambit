#!/bin/bash
#SBATCH --partition=ambit
#SBATCH --ntasks=1
#SBATCH --mem=128M
#SBATCH --time=3
set -euo pipefail
python3 marker.py read
