from __future__ import annotations

from pathlib import Path

from src.ambit.network_bind_qualification_linux_v03 import (
    NetworkBindQualificationLinuxV03Configuration,
    qualification_cell,
    workload_command,
)
from src.ambit.schemas.network_sensor_qualification import NetworkQualificationProfile


ROOT = Path(__file__).resolve().parents[2]
SENSOR = ROOT / "src/ambit/sensors/network"


def configuration(tmp_path: Path, profile: NetworkQualificationProfile) -> NetworkBindQualificationLinuxV03Configuration:
    return NetworkBindQualificationLinuxV03Configuration(
        collector=tmp_path / "collector",
        bpf_object=tmp_path / "sensor.bpf.o",
        workload=tmp_path / "workload",
        cgroup_probe=tmp_path / "probe",
        cgroup_parent=Path("/sys/fs/cgroup"),
        output_directory=tmp_path / "evidence",
        cluster_name="white-lion",
        profile=profile,
    )


def test_loss_cell_freezes_deliberately_lossy_boundary() -> None:
    cell = qualification_cell(NetworkQualificationProfile.LOSS_SENTINEL)

    assert cell.expected_attempts == 16_384
    assert cell.ring_capacity_bytes == 4_096
    assert cell.drain_interval_microseconds == 1_000_000


def test_interruption_command_exposes_only_private_gate_descriptors(tmp_path: Path) -> None:
    value = configuration(tmp_path, NetworkQualificationProfile.INTERRUPTED_INFLIGHT)
    command = workload_command(
        value, Path("/sys/fs/cgroup/cell"), 41, "9", 10, 11, tmp_path / "truth"
    )

    assert command[-3:] == (str(value.workload), "10", "11")


def test_fault_sources_freeze_ring_loss_and_inflight_detection() -> None:
    bpf = (SENSOR / "network_socket_loss_v03.bpf.c").read_text()
    collector = (SENSOR / "network_socket_loss_collector_v03.c").read_text()
    collector_base = (
        SENSOR / "network_connect_qualification_collector_v01.c"
    ).read_text()
    interruption = (SENSOR / "network_qualification_interruption_workload_v03.c").read_text()
    loss_workload = (SENSOR / "network_qualification_loss_workload_v03.c").read_text()
    build = (ROOT / "scripts/prepare_network_fault_v03.sh").read_text()

    assert "AMBIT_NETOP3_RING_BYTES 4096U" in bpf
    assert "AMBIT_COLLECTOR_INITIAL_DRAIN_DELAY_NS 1000000000L" in collector
    assert "#include <time.h>" in collector_base
    assert "nanosleep(&delay, &delay)" in collector_base
    assert 'inet_pton(AF_INET, "192.0.2.1"' in interruption
    assert "AMBIT_STRESS_MAX_ATTEMPTS 16384U" in loss_workload
    assert "-Wall -Wextra -Werror -pedantic" in build
    assert "network_socket_loss_v03.bpf.c" in build
    assert "network_socket_interruption_v03.bpf.c" in build
    assert 'echo "source_${source}_sha256=' in build


def test_fault_playbook_freezes_distinct_artifacts_and_seals_campaign() -> None:
    playbook = (
        ROOT / "deploy/ansible/network_fault_qualification_v03.yml"
    ).read_text()

    assert "loss-sentinel" in playbook
    assert "interrupted-inflight" in playbook
    assert "ambit_netfault_v03_loss_collector_sha256" in playbook
    assert "ambit_netfault_v03_interruption_collector_sha256" in playbook
    assert "SHA256SUMS.root.partial" in playbook
    assert "src.ambit.network_fault_qualification_linux_v03_cli" in playbook
