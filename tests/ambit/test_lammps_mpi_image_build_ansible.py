from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
DEFINITION = ROOT / "deploy" / "ansible" / "lammps_mpi_qualification_v01.def"
PLAYBOOK = ROOT / "deploy" / "ansible" / "lammps_mpi_image_build_v01.yml"
LAUNCHER = ROOT / "deploy" / "ansible" / "run_lammps_mpi_image_build_v01.sh"
COMPATIBILITY_PATCH = (
    ROOT / "deploy" / "ansible" / "mpich_5_0_2_slurm_pmi2_keyval_compat_v01.patch"
)

LAMMPS_SHA256 = "a3daf373ff07b8dd98773f2eed2707d0bc5dac96ee2a2599b0d2d98d91c9d20a"
MPICH_SHA256 = "928c2f18d350a91443fe8024ad01ce2c6009e9c551e0a73e797fc567f119137d"
SLURM_SHA256 = "c7c8678f5fede6cdcaa2ad3ff39d7321f1ece9a0b36c433eaef104f55dfa8936"
PATCH_SHA256 = "eb22359dcad5e5fb20912a60272c4465630ae3a45b154365f726636a06a02c8d"
BASE_MANIFEST = "sha256:08ea48a03a3e78ebc7cd526e6a275053223aadd88bfc09cc49b06d5281525fde"


def _read(path: Path) -> str:
    assert path.is_file(), f"required LAMMPS image-build file is missing: {path}"
    return path.read_text(encoding="utf-8")


def test_definition_pins_sources_and_builds_container_owned_mpi() -> None:
    source = _read(DEFINITION)

    assert f"From: ubuntu@{BASE_MANIFEST}" in source
    assert "lammps-src-30Sep2026.tar.gz" in source
    assert "mpich-5.0.2.tar.gz" in source
    assert "slurm-25.05.3.tar.bz2" in source
    for digest in (LAMMPS_SHA256, MPICH_SHA256, SLURM_SHA256, PATCH_SHA256):
        assert digest in source

    assert "--with-pmi=pmi2" in source
    assert "--with-pmilib=slurm" in source
    assert "--with-pm=no" in source
    assert "--with-slurm=/opt/ambit/slurm" in source
    assert "\n        file \\" in source
    assert "make -s -C contribs/pmi2 -j2 install" in source
    assert "test -f /opt/ambit/slurm/include/slurm/pmi2.h" in source
    assert "test -f /opt/ambit/slurm/lib/libpmi2.so" in source
    assert "mpich_5_0_2_slurm_pmi2_keyval_compat_v01.patch" in source
    assert "patch --batch --forward --fuzz=0 -p1" in source
    assert "-D BUILD_MPI=ON" in source
    assert "-D BUILD_OMP=OFF" in source
    assert "/opt/ambit/mpich/bin/mpicxx" in source
    assert "cmake --build build-ambit --parallel 2" in source
    assert "-- --quiet" not in source
    assert "test -x /opt/ambit/lammps/bin/lmp" in source
    assert "ldd /opt/ambit/lammps/bin/lmp" in source
    assert "/opt/ambit/lammps/bin/lmp -help" not in source
    assert "curl " not in source
    assert "wget " not in source
    assert "git clone" not in source
    assert "%runscript" not in source


def test_mpich_compatibility_patch_is_narrow_and_content_identified() -> None:
    source = _read(COMPATIBILITY_PATCH)

    assert "src/util/mpir_pmi2.inc" in source
    assert "#if defined(MISSING_PMI2_KEYVAL_T) || defined(USE_PMI2_SLURM)" in source
    assert "-#ifdef MISSING_PMI2_KEYVAL_T" in source
    assert "src/util/mpir_pmi.c" not in source
    assert "configure" not in source


def test_build_playbook_is_single_node_fail_closed_and_manifest_last() -> None:
    playbook = yaml.safe_load(_read(PLAYBOOK))[0]
    source = _read(PLAYBOOK)

    assert playbook["hosts"] == "white-lion-node3"
    assert playbook["gather_facts"] is False
    assert playbook["become"] is True
    assert "ansible_play_hosts_all | length == 1" in source
    assert "checksum_algorithm: sha256" in source
    for digest in (LAMMPS_SHA256, MPICH_SHA256, SLURM_SHA256, PATCH_SHA256):
        assert digest in source
    assert "/usr/bin/apptainer" in source
    assert "build" in source
    assert "inspect" in source
    assert "exec" in source
    assert "/usr/bin/ldd" in source
    assert "'libmpi.so' in ambit_lammps_image_lmp_linkage.stdout" in source
    assert "'not found' not in ambit_lammps_image_lmp_linkage.stdout" in source
    assert "SHA256SUMS" in source
    assert "mv" in source
    assert "state: absent" not in source
    assert "ansible.builtin.shell:" not in source
    assert "ansible.builtin.raw:" not in source


def test_launcher_uses_fixed_white_lion_wrapper_and_explicit_build_id() -> None:
    source = _read(LAUNCHER)

    assert 'if [[ "$#" -ne 1 ]]' in source
    assert 'AMBIT_ANSIBLE_LIMIT="white-lion-node3"' in source
    assert "export AMBIT_ANSIBLE_LIMIT" in source
    assert '"$script_dir/run_white_lion_ansible.sh"' in source
    assert '"$script_dir/lammps_mpi_image_build_v01.yml"' in source
    assert "ansible-playbook" not in source
    assert "ambit_lammps_image_build_id" in source
