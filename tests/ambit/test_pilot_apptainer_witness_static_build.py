from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).parents[2]
SCRIPT = ROOT / "scripts" / "prepare_pilot_apptainer_witness_v01.sh"


def test_witness_static_build_is_explicit_reproducible_and_fail_closed() -> None:
    text = SCRIPT.read_text(encoding="utf-8")

    for value in (
        "set -euo pipefail",
        "umask 077",
        'STAGING_DIRECTORY="$PROJECT_ROOT/build/pilot-apptainer-witness-v01"',
        "witness_main_v01.c",
        "witness_json_v01.c",
        "gate_store_v01.c",
        "gate_wait_v01.c",
        "pkg-config --cflags --static json-c",
        "pkg-config --libs --static json-c",
        "-std=c11",
        "-O2",
        "-Wall",
        "-Wextra",
        "-Werror",
        "-pedantic",
        "-D_POSIX_C_SOURCE=200809L",
        "-static",
        "statically linked",
        "witness-build-provenance.txt",
        "source_sha256",
        "dependency_versions_begin",
        "compiler_version_begin",
        "refusing to replace existing staging directory",
    ):
        assert value in text
    assert 'chmod 0555 "$WITNESS_EXECUTABLE"' in text
    assert 'chmod 0444 "$PROVENANCE"' in text
    assert 'mv "$TEMPORARY_DIRECTORY" "$STAGING_DIRECTORY"' in text
