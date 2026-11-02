#!/usr/bin/env bash
set -euo pipefail

if [[ "$#" -ne 1 ]]; then
    echo "usage: run_lammps_portable_verification_v01.sh QUALIFICATION_ID" >&2
    exit 2
fi

qualification_id="$1"
if [[ ! "$qualification_id" =~ ^lammps-portable-verification-[0-9]{8}-[0-9]{3}$ ]]; then
    echo "invalid LAMMPS portable verification ID: $qualification_id" >&2
    exit 2
fi

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
project_root="$(cd -- "$script_dir/../.." && pwd -P)"
playbook="$script_dir/lammps_portable_verification_v01.yml"
implementation="$project_root/src/ambit/lammps_portable_verification.py"
cli="$project_root/src/ambit/lammps_portable_verification_cli.py"
local_python="$project_root/.venv/bin/python"
local_profile="/private/tmp/${qualification_id}-profile"

if [[ ! -f "$local_python" ]]; then
    echo "local AMBIT test interpreter is missing: $local_python" >&2
    exit 2
fi
if [[ -e "$local_profile" ]]; then
    echo "local portable-verification profile already exists: $local_profile" >&2
    exit 2
fi

mkdir -m 0700 "$local_profile"
set +e
(
    cd "$project_root"
    PYTHONDONTWRITEBYTECODE=1 "$local_python" -m pytest -q tests/ambit \
        --junitxml="$local_profile/junit.xml"
) >"$local_profile/pytest.stdout" 2>"$local_profile/pytest.stderr"
pytest_rc=$?
set -e
if [[ "$pytest_rc" -ne 0 ]]; then
    echo "portable pytest failed rc=$pytest_rc; retained=$local_profile" >&2
    exit "$pytest_rc"
fi

PYTHONPATH="$project_root" PYTHONDONTWRITEBYTECODE=1 \
    "$local_python" -m src.ambit.lammps_portable_verification_cli create \
    "$qualification_id" "$project_root" "$local_profile/junit.xml" \
    "$pytest_rc" "$local_profile" >/dev/null
PYTHONPATH="$project_root" PYTHONDONTWRITEBYTECODE=1 \
    "$local_python" -m src.ambit.lammps_portable_verification_cli verify \
    "$local_profile" --repository-root "$project_root" >/dev/null
chmod 0444 \
    "$local_profile/junit.xml" \
    "$local_profile/pytest.stdout" \
    "$local_profile/pytest.stderr" \
    "$local_profile/test-manifest.json" \
    "$local_profile/qualification.json"

sha256() {
    shasum -a 256 "$1" | awk '{print $1}'
}

AMBIT_ANSIBLE_LIMIT="white-lion-node3"
export AMBIT_ANSIBLE_LIMIT

"$script_dir/run_white_lion_ansible.sh" \
    "$playbook" \
    -e "ambit_lammps_portable_qualification_id=$qualification_id" \
    -e "ambit_lammps_portable_local_source=$local_profile" \
    -e "ambit_lammps_portable_implementation_sha256=$(sha256 "$implementation")" \
    -e "ambit_lammps_portable_cli_sha256=$(sha256 "$cli")" \
    -e "ambit_lammps_portable_playbook_sha256=$(sha256 "$playbook")"

echo "local_profile=$local_profile"
echo "verification=pass"

