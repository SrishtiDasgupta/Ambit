from __future__ import annotations

from pathlib import Path


PROJECT_ROOT = Path(__file__).parents[2]
DEFINITION = (
    PROJECT_ROOT / "containers" / "ambit" / "pilot_csv_summary_v01.def"
)
PREPARATION_SCRIPT = (
    PROJECT_ROOT / "scripts" / "prepare_pilot_csv_summary_sif_v01.sh"
)

AMD64_MANIFEST = (
    "sha256:08ea48a03a3e78ebc7cd526e6a275053223aadd88bfc09cc49b06d5281525fde"
)
INDEX_DIGEST = (
    "sha256:5ec03bb3441e8b0bf3b4f9cd4629a1ae763010dc3035bb8da3ae6cf026486401"
)
SOURCE_SHA256 = (
    "c122e0c0fbe3498ed7c8f9222aec81797b8d6503bbad3b70a18123da632eacad"
)
INPUT_SHA256 = (
    "4bf52ef5f6a4bb4d36efed5a331d561e4f0a7d2d25f77f48345f89ba364374e0"
)
OUTPUT_SHA256 = (
    "9f2926a86bcdbde6b2704d75758be510ad30c76e47fc62879507c414c7d2d2fe"
)


def read_required(path: Path) -> str:
    assert path.is_file(), f"required pilot SIF source is missing: {path}"
    return path.read_text(encoding="utf-8")


def test_sif_uses_the_exact_linux_amd64_base_manifest() -> None:
    definition = read_required(DEFINITION)

    assert "Bootstrap: docker" in definition
    assert f"From: ubuntu@{AMD64_MANIFEST}" in definition
    assert f"ambit.base.index.digest {INDEX_DIGEST}" in definition
    assert f"ambit.base.manifest.digest {AMD64_MANIFEST}" in definition
    assert "ambit.image.version 0.1" in definition
    assert "org.opencontainers.image.version 0.1" not in definition
    assert "From: ubuntu:" not in definition


def test_sif_contains_only_the_frozen_worker_boundary() -> None:
    definition = read_required(DEFINITION)

    expected_files = (
        "build/pilot-sif-v01/pilot-csv-summary "
        "/opt/ambit/bin/pilot-csv-summary",
        "src/ambit/pilot/csv_summary_worker_v01.c "
        "/opt/ambit/share/csv_summary_worker_v01.c",
        "src/ambit/pilot/input_v01.csv /opt/ambit/share/input_v01.csv",
        "build/pilot-sif-v01/worker-build-provenance.txt "
        "/opt/ambit/share/worker-build-provenance.txt",
    )
    for expected in expected_files:
        assert expected in definition

    assert "ambit.task.id pilot-csv-summary/0.1" in definition
    assert f"ambit.worker.source.sha256 {SOURCE_SHA256}" in definition
    assert f"ambit.task.input.sha256 {INPUT_SHA256}" in definition
    assert f"ambit.task.output.sha256 {OUTPUT_SHA256}" in definition
    assert "%runscript" not in definition

    for forbidden in ("apt-get", "apt ", "curl", "wget", "pip ", "git clone"):
        assert forbidden not in definition


def test_sif_install_and_self_test_are_exact_and_non_mutating() -> None:
    definition = read_required(DEFINITION)

    assert "chmod 0555 /opt/ambit/bin/pilot-csv-summary" in definition
    assert "chmod 0444 /opt/ambit/share/input_v01.csv" in definition
    assert "export LC_ALL=C" in definition
    assert "export TZ=UTC" in definition
    assert f'echo "{INPUT_SHA256}  /opt/ambit/share/input_v01.csv"' in definition
    assert f'echo "{OUTPUT_SHA256}  $result"' in definition
    assert (
        "/opt/ambit/bin/pilot-csv-summary "
        "/opt/ambit/share/input_v01.csv \"$result\""
    ) in definition


def test_worker_preparation_is_strict_static_and_records_provenance() -> None:
    script = read_required(PREPARATION_SCRIPT)

    assert "set -euo pipefail" in script
    assert 'STAGING_DIRECTORY="$PROJECT_ROOT/build/pilot-sif-v01"' in script
    for flag in (
        "-std=c11",
        "-O2",
        "-Wall",
        "-Wextra",
        "-Werror",
        "-pedantic",
        "-static",
        "-lcrypto",
        "-ldl",
        "-pthread",
    ):
        assert flag in script

    assert "worker-build-provenance.txt" in script
    assert "cc --version" in script
    assert "sha256sum" in script
    assert "statically linked" in script
    assert INPUT_SHA256 in script
    assert OUTPUT_SHA256 in script
