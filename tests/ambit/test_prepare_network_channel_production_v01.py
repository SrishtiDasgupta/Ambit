from __future__ import annotations

import subprocess
from pathlib import Path


ROOT = Path(__file__).parents[2]
SCRIPT = ROOT / "scripts" / "prepare_network_channel_production_v01.sh"


def test_production_network_build_is_strict_and_role_complete() -> None:
    payload = SCRIPT.read_text(encoding="utf-8")

    assert subprocess.run(
        ("/bin/sh", "-n", str(SCRIPT)), check=False
    ).returncode == 0
    assert "-Wall -Wextra -Werror -pedantic" in payload
    assert "network_socket_transfer_v03.bpf.c" in payload
    assert "network_socket_shutdown_v03.bpf.c" in payload
    assert "network_dns_calibration_v01.bpf.c" in payload
    assert "network_socket_transfer_collector_v03.c" in payload
    assert "network_socket_shutdown_collector_v03.c" in payload
    assert "network_dns_calibration_collector_v01.c" in payload
    assert "network_channel_qualification_workload_v01.c" in payload
    assert "network-channel-qualification-workload-v01" in payload
    assert "network_channel_lifecycle_subject_v01.c" in payload
    assert "network_channel_lifecycle_fault_v01.c" in payload
    assert "ambit-network-channel-fault-readiness-exit-v01" in payload
    assert "ambit-network-channel-fault-readiness-timeout-v01" in payload
    assert "ambit-network-channel-fault-shutdown-timeout-v01" in payload
    assert "ambit-network-channel-fault-invalid-exit-v01" in payload
    assert "network_channel_runtime.py" in payload
    assert "runtime-source-SHA256SUMS" in payload
    assert "src/ambit/network_channel_qualification.py" in payload
    assert "src/ambit/network_channel_qualification_linux.py" in payload
    assert "src/ambit/network_channel_qualification_linux_cli.py" in payload
    assert "src/ambit/network_channel_qualification_verifier.py" in payload
    assert "src/ambit/network_channel_qualification_verifier_cli.py" in payload
    assert "src/ambit/network_channel_lifecycle_qualification.py" in payload
    assert "src/ambit/network_channel_lifecycle_qualification_linux.py" in payload
    assert "src/ambit/network_channel_lifecycle_qualification_linux_cli.py" in payload
    assert "src/ambit/network_channel_lifecycle_qualification_verifier_cli.py" in payload
    assert "src/ambit/network_channel_lifecycle_campaign.py" in payload
    assert "src/ambit/network_channel_lifecycle_campaign_cli.py" in payload
    assert "src/ambit/network_channel_preservation.py" in payload
    assert "src/ambit/network_channel_preservation_cli.py" in payload
    assert "refusing to replace existing staging directory" in payload
