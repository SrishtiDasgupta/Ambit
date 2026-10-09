from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).parents[2]
GATE = ROOT / "src" / "ambit" / "pilot_gate"
EXPECTED = (
    "gate_main_v01.c",
    "gate_identity_linux_v01.c",
    "gate_identity_linux_v01.h",
    "gate_json_v01.c",
    "gate_json_v01.h",
    "gate_store_v01.c",
    "gate_store_v01.h",
    "gate_wait_v01.c",
    "gate_wait_v01.h",
)


def test_gate_sources_are_explicit_and_separated_by_responsibility() -> None:
    for name in EXPECTED:
        path = GATE / name
        assert path.is_file(), f"missing compiled gate source: {path}"
        assert path.read_bytes(), f"empty compiled gate source: {path}"


def test_gate_never_uses_a_shell_or_path_search_for_the_next_command() -> None:
    combined = "\n".join(
        (GATE / name).read_text(encoding="utf-8")
        for name in EXPECTED
        if name.endswith(".c")
    )

    for forbidden in (
        "system(",
        "popen(",
        "execl(",
        "execlp(",
        "execvp(",
        '"/bin/sh"',
        '"/bin/bash"',
    ):
        assert forbidden not in combined
    assert "execve(" in combined


def test_gate_freezes_protocol_timing_and_json_c_dependency() -> None:
    main = (GATE / "gate_main_v01.c").read_text(encoding="utf-8")
    json_source = (GATE / "gate_json_v01.c").read_text(encoding="utf-8")
    wait_source = (GATE / "gate_wait_v01.c").read_text(encoding="utf-8")

    assert "ambit.pilot-barrier/v0.1" in json_source
    assert "ambit.pilot-barrier/v0.2" in json_source
    assert "sensor_bindings_valid" in json_source
    assert '"filesystem"' in json_source
    assert '"process-lifecycle"' in json_source
    assert "json_object_from_file" not in json_source
    assert "json_tokener_parse_ex" in json_source
    assert "AMBIT_GATE_TIMEOUT_SECONDS_V01 120" in wait_source
    assert "AMBIT_GATE_POLL_NANOSECONDS_V01 100000000L" in wait_source
    assert "--timeout" not in main
    assert "--poll" not in main
