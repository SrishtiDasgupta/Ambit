from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from src.ambit.filesystem_capability_probe import (
    FILESYSTEM_CAPABILITY_CANDIDATES_V01,
    FilesystemCapabilityProbeCandidate,
    FilesystemCapabilityProbeResult,
    encode_filesystem_capability_probe_result,
)


ROOT = Path(__file__).resolve().parents[2]


def payload() -> bytes:
    candidates = []
    for index, (name, capability) in enumerate(
        FILESYSTEM_CAPABILITY_CANDIDATES_V01
    ):
        supported = index != 4
        candidates.append(
            FilesystemCapabilityProbeCandidate(
                name=name,
                capability=capability,
                open_status=0,
                program_status=0,
                load_status=0 if supported else -22,
                attach_status=0 if supported else -125,
                supported=supported,
            )
        )
    return encode_filesystem_capability_probe_result(
        FilesystemCapabilityProbeResult(candidates=tuple(candidates))
    )


def run(path: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "src.ambit.filesystem_capability_probe_cli",
            str(path),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def test_cli_independently_validates_and_summarizes_all_candidates(
    tmp_path: Path,
) -> None:
    result = tmp_path / "probe-result.json"
    result.write_bytes(payload())

    completed = run(result)

    assert completed.returncode == 0, completed.stderr
    assert completed.stderr == ""
    assert len(completed.stdout.splitlines()) == 8
    assert "lsm-file-open-dpath\tunsupported\tload_status=-22" in completed.stdout
    assert completed.stdout.endswith("validation=pass\tsupported=6/7\n")


def test_cli_rejects_noncanonical_or_symlinked_input(tmp_path: Path) -> None:
    malformed = tmp_path / "malformed.json"
    malformed.write_bytes(payload().replace(b'":', b'": ', 1))
    rejected = run(malformed)
    assert rejected.returncode == 65
    assert rejected.stdout == ""
    assert "not canonical" in rejected.stderr

    canonical = tmp_path / "canonical.json"
    canonical.write_bytes(payload())
    symlink = tmp_path / "symlink.json"
    symlink.symlink_to(canonical)
    rejected_symlink = run(symlink)
    assert rejected_symlink.returncode == 66
    assert rejected_symlink.stdout == ""
    assert "regular non-symlink" in rejected_symlink.stderr
