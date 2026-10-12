from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from src.ambit.network_capability_probe import (
    NETWORK_CAPABILITY_CANDIDATES_V01,
    NetworkCapabilityProbeCandidate,
    NetworkCapabilityProbeResult,
    encode_network_capability_probe_result,
)


ROOT = Path(__file__).resolve().parents[2]


def payload() -> bytes:
    candidates = []
    for index, (name, capability) in enumerate(NETWORK_CAPABILITY_CANDIDATES_V01):
        supported = index != 15
        candidates.append(
            NetworkCapabilityProbeCandidate(
                name=name,
                capability=capability,
                open_status=0,
                program_status=0,
                load_status=0 if supported else -22,
                attach_status=0 if supported else -125,
                supported=supported,
            )
        )
    return encode_network_capability_probe_result(
        NetworkCapabilityProbeResult(candidates=tuple(candidates))
    )


def run(path: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "src.ambit.network_capability_probe_cli", str(path)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def test_cli_validates_and_reports_the_explicit_scope(tmp_path: Path) -> None:
    result = tmp_path / "probe-result.json"
    result.write_bytes(payload())
    completed = run(result)
    assert completed.returncode == 0, completed.stderr
    assert completed.stderr == ""
    assert len(completed.stdout.splitlines()) == 31
    assert "fentry-security-socket-connect-sockaddr\tunsupported\tload_status=-22" in completed.stdout
    assert "probe_scope=load-attach-and-minimal-sockaddr-read" in completed.stdout
    assert "dns_semantic_source=not-tested-by-kernel-hook-probe" in completed.stdout
    assert completed.stdout.endswith("validation=pass\tsupported=27/28\n")


def test_cli_rejects_noncanonical_or_symlinked_input(tmp_path: Path) -> None:
    malformed = tmp_path / "malformed.json"
    malformed.write_bytes(payload().replace(b'":', b'": ', 1))
    assert run(malformed).returncode == 65
    canonical = tmp_path / "canonical.json"
    canonical.write_bytes(payload())
    symlink = tmp_path / "symlink.json"
    symlink.symlink_to(canonical)
    rejected = run(symlink)
    assert rejected.returncode == 66
    assert "regular non-symlink" in rejected.stderr
