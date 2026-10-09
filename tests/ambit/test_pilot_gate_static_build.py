from __future__ import annotations

from pathlib import Path


PROJECT_ROOT = Path(__file__).parents[2]
SCRIPT = PROJECT_ROOT / "scripts" / "prepare_pilot_gate_v01.sh"
GATE = PROJECT_ROOT / "src" / "ambit" / "pilot_gate"
SOURCES = (
    "gate_main_v01.c",
    "gate_identity_linux_v01.c",
    "gate_json_v01.c",
    "gate_store_v01.c",
    "gate_wait_v01.c",
)
HEADERS = (
    "gate_identity_linux_v01.h",
    "gate_json_v01.h",
    "gate_store_v01.h",
    "gate_wait_v01.h",
)


def test_static_gate_preparation_is_explicit_and_fail_closed() -> None:
    text = SCRIPT.read_text(encoding="utf-8")

    assert "set -euo pipefail" in text
    assert "umask 077" in text
    assert 'BUILD_LABEL="${1:-v01}"' in text
    assert 'STAGING_DIRECTORY="$PROJECT_ROOT/build/pilot-gate-$BUILD_LABEL"' in text
    assert "BUILD_LABEL must contain only" in text
    assert "refusing to replace existing staging directory" in text
    assert "mktemp -d" in text
    assert "trap 'rm -rf --" in text
    assert 'mv "$TEMPORARY_DIRECTORY" "$STAGING_DIRECTORY"' in text


def test_static_gate_build_freezes_sources_flags_and_dependencies() -> None:
    text = SCRIPT.read_text(encoding="utf-8")

    for name in (*SOURCES, *HEADERS):
        assert name in text
    for value in (
        "pkg-config --cflags --static json-c openssl",
        "pkg-config --libs --static json-c openssl",
        "-std=c11",
        "-O2",
        "-Wall",
        "-Wextra",
        "-Werror",
        "-pedantic",
        "-D_POSIX_C_SOURCE=200809L",
        "-static",
    ):
        assert value in text


def test_static_gate_is_checked_and_hash_sealed() -> None:
    text = SCRIPT.read_text(encoding="utf-8")

    assert 'file "$GATE_EXECUTABLE"' in text
    assert "statically linked" in text
    assert '"$GATE_EXECUTABLE" --help' in text
    assert "gate-build-provenance.txt" in text
    assert "source_sha256" in text
    assert "dependency_versions_begin" in text
    assert "pkg-config --modversion json-c openssl" in text
    assert "compiler_version_begin" in text
    assert "cc --version" in text
    assert 'chmod 0555 "$GATE_EXECUTABLE"' in text
    assert 'chmod 0444 "$PROVENANCE"' in text
    assert 'sha256sum "$STAGING_DIRECTORY/ambit-pilot-gate-v01"' in text


def test_gate_source_inventory_matches_the_build_contract() -> None:
    assert tuple(sorted(path.name for path in GATE.glob("*.c"))) == tuple(
        sorted(SOURCES)
    )
    assert tuple(sorted(path.name for path in GATE.glob("*.h"))) == tuple(
        sorted(HEADERS)
    )
