from __future__ import annotations

from pathlib import Path


SCRIPT = (
    Path(__file__).resolve().parents[2]
    / "scripts/prepare_network_socket_bind_v03.sh"
)


def test_build_script_is_reproducible_strict_and_complete() -> None:
    source = SCRIPT.read_text(encoding="utf-8")

    assert "set -eu" in source
    assert 'if [ "$(uname -s)" != "Linux" ]' in source
    assert '-fdebug-prefix-map="$temporary_directory"=/ambit/build' in source
    assert '-fdebug-prefix-map="$project_root"=/ambit/source' in source
    assert "-std=c11 -Wall -Wextra -Werror -pedantic" in source
    assert "-target bpf" in source
    assert "network_socket_bind_v03.bpf.c" in source
    assert "network_socket_collector_v03.c" in source
    assert "network_qualification_bind_workload_v03.c" in source
    assert "refusing to replace existing staging directory" in source
    assert 'sha256sum "$staging_directory"/*' in source
