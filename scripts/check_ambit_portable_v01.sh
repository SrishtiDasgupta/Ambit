#!/bin/sh
set -eu

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repository_root=$(CDPATH= cd -- "$script_dir/.." && pwd)
python_command=${PYTHON:-python3}

cd "$repository_root"
PYTHONPYCACHEPREFIX="$repository_root/.pytest_cache/pycache" \
    "$python_command" -m compileall -q src/ambit
"$python_command" -m pytest -q tests/ambit
