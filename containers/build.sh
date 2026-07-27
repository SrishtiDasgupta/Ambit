#!/bin/bash
# Build container images for the experiment.
# Run from the project root directory.
#
# SITE_CONFIG: Adjust paths and registry as needed for your cluster.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

echo "=== Building C interceptors ==="
cd "$PROJECT_ROOT/src/instrumentation/c"
make clean && make
echo "Built: network_intercept.so, filesystem_intercept.so"

echo ""
echo "=== Building Apptainer image ==="
cd "$PROJECT_ROOT"
apptainer build containers/hpc-agent-apptainer.sif containers/apptainer.def
echo "Built: containers/hpc-agent-apptainer.sif"

echo ""
echo "=== Building Enroot image ==="
cd "$PROJECT_ROOT"
docker build -t hpc-agent-enroot -f containers/enroot/Dockerfile .
enroot import dockerd://hpc-agent-enroot
echo "Built: hpc-agent-enroot Enroot squashfs"

echo ""
echo "=== Done ==="
echo "Apptainer: containers/hpc-agent-apptainer.sif"
echo "Enroot:    hpc-agent-enroot.sqsh"
