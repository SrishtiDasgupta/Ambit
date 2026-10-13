import subprocess
import sys
from pathlib import Path

from src.ambit.network_dns_capability_probe import (
    CANDIDATES,
    NOT_ATTEMPTED,
    NetworkDnsCapabilityCandidate,
    NetworkDnsCapabilityResult,
    encode_network_dns_capability_result,
)


ROOT = Path(__file__).resolve().parents[2]


def payload() -> bytes:
    candidates = []
    for index, (name, capability) in enumerate(CANDIDATES):
        supported = index == 0
        candidates.append(
            NetworkDnsCapabilityCandidate(
                name,
                capability,
                0,
                0,
                0 if supported else -22,
                0 if supported else NOT_ATTEMPTED,
                supported,
            )
        )
    return encode_network_dns_capability_result(
        NetworkDnsCapabilityResult(tuple(candidates))
    )


def run(path: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "src.ambit.network_dns_capability_probe_cli", str(path)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def test_dns_cli_reports_stage_failure_and_claim_limit(tmp_path: Path) -> None:
    result = tmp_path / "probe-result.json"
    result.write_bytes(payload())

    completed = run(result)

    assert completed.returncode == 0, completed.stderr
    assert "cgroup-skb-egress-packet-prefix-read\tsupported\tall_status=0" in completed.stdout
    assert "cgroup-skb-ingress-packet-prefix-read\tunsupported\tload_status=-22" in completed.stdout
    assert "probe_scope=cgroup-v2-load-attach-and-minimal-packet-read" in completed.stdout
    assert "dns_semantic_source=not-yet-calibrated" in completed.stdout
    assert completed.stdout.endswith("validation=pass\tsupported=1/2\n")


def test_dns_cli_rejects_symlink_and_noncanonical_input(tmp_path: Path) -> None:
    canonical = tmp_path / "canonical.json"
    canonical.write_bytes(payload())
    symlink = tmp_path / "symlink.json"
    symlink.symlink_to(canonical)
    assert run(symlink).returncode == 66

    malformed = tmp_path / "malformed.json"
    malformed.write_bytes(payload().replace(b'":', b'": ', 1))
    assert run(malformed).returncode == 65
