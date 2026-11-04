from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SENSOR = ROOT / "src/ambit/sensors/network"


def test_dns_calibration_abi_is_fixed_and_loss_accounted() -> None:
    abi = (SENSOR / "network_dns_calibration_abi_v01.h").read_text()

    assert "AMBIT_NETWORK_DNS_RECORD_BYTES_V01 1120U" in abi
    assert "query_payload[AMBIT_NETWORK_DNS_PAYLOAD_BYTES_V01]" in abi
    assert "response_payload[AMBIT_NETWORK_DNS_PAYLOAD_BYTES_V01]" in abi
    for counter in (
        "queries_observed",
        "responses_observed",
        "ring_events_submitted",
        "ring_reservation_failures",
        "pending_misses",
        "pending_update_failures",
    ):
        assert counter in abi


def test_dns_calibration_bpf_joins_only_controlled_udp_dns() -> None:
    source = (SENSOR / "network_dns_calibration_v01.bpf.c").read_text()

    assert "#define AMBIT_NETWORK_DNS_RING_BYTES 262144U" in source
    assert "__uint(max_entries, AMBIT_NETWORK_DNS_RING_BYTES)" in source
    assert 'SEC("cgroup_skb/egress")' in source
    assert 'SEC("cgroup_skb/ingress")' in source
    assert "bpf_skb_load_bytes" in source
    assert "ambit_dns_pending_v01" in source
    assert "ambit_dns_events_v01" in source
    assert "server_port" in source
    assert "subject_tgid" in source
    assert "bpf_get_current_pid_tgid" not in source
    assert "bpf_get_current_uid_gid" not in source
    assert "bpf_get_current_cgroup_id" not in source
    assert "bpf_get_current_comm" not in source
    assert "length & (AMBIT_NETWORK_DNS_PAYLOAD_BYTES_V01 - 1U)" in source
    assert "zero_record_v01" in source
    assert "copy_record_v01" in source
    assert "__builtin_memset" not in source
    assert "__builtin_memcpy" not in source


def test_dns_collector_attaches_both_hooks_and_fails_closed() -> None:
    source = (SENSOR / "network_dns_calibration_collector_v01.c").read_text()

    assert "bpf_program__attach_cgroup" in source
    assert "ambit_dns_query_egress_v01" in source
    assert "ambit_dns_response_ingress_v01" in source
    assert "ring_buffer__poll" in source
    assert "detected-incomplete" in source
    assert "pending_queries" in source
    assert "O_EXCL" in source
    assert "subject_pid" in source
    assert "subject_uid" in source
    assert "subject_comm" in source


def test_dns_calibration_build_is_reproducible_and_source_bound() -> None:
    source = (ROOT / "scripts/prepare_network_dns_calibration_v01.sh").read_text()

    assert "AMBIT_VMLINUX_H" in source
    assert "-Wall -Wextra -Werror -pedantic" in source
    assert "-fdebug-prefix-map=" in source
    assert "network_dns_calibration_v01.bpf.c" in source
    assert "network_dns_calibration_collector_v01.c" in source
    assert "network_dns_calibration_abi_v01.h" in source
    assert "network_dns_packet_projection.py" in source
    assert "network_dns_calibration_capture.py" in source
    assert "bpf_object_sha256=" in source
    assert "collector_sha256=" in source
    assert "network_dns_calibration_workload_v01.py" in source
    assert "network_dns_calibration_linux_v01.py" in source
    assert "network_dns_calibration_campaign.py" in source
    assert "network_dns_calibration_campaign_cli.py" in source
    assert "campaign_verifier_sha256=" in source
    assert "ambit-network-cgroup-id-v01" in source
    assert "runtime-source-SHA256SUMS" in source
    assert "network_sensor_qualification_validator.py" in source
    assert "jsonl_network_sensor_records.py" in source


def test_dns_calibration_campaign_is_single_node_sealed_and_three_profile() -> None:
    source = (ROOT / "deploy/ansible/network_dns_calibration_v01.yml").read_text()

    assert "ansible_play_hosts_all | length == 1" in source
    assert "become_user: root" in source
    assert "network_dns_calibration_linux_v01_cli" in source
    assert "dns-success" in source
    assert "dns-no-answer" in source
    assert "dns-failure" in source
    assert "checksum_algorithm: sha256" in source
    assert "ambit_dns_calibration_runtime_source_manifest_sha256" in source
    assert "sha256sum -c" in source
    assert "! -name SHA256SUMS.partial" in source
    assert "Atomically publish DNS calibration evidence" in source
