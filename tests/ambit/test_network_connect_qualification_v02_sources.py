from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SENSOR = ROOT / "src/ambit/sensors/network"


def test_v02_bpf_preserves_connect_results_and_all_required_endpoint_forms() -> None:
    source = (SENSOR / "network_connect_qualification_v02.bpf.c").read_text()

    assert 'SEC("tracepoint/syscalls/sys_enter_connect")' in source
    assert 'SEC("fentry/security_socket_connect")' in source
    assert 'SEC("tracepoint/syscalls/sys_exit_connect")' in source
    assert "bpf_probe_read_user(raw, sizeof(raw), address)" in source
    assert "bpf_probe_read_user_str(pending->remote_address" in source
    assert "index < AMBIT_NETWORK_CONNECT_QUALIFICATION_ADDRESS_BYTES_V02" not in source
    assert "AMBIT_AF_INET6" in source
    assert "AMBIT_AF_UNIX" in source
    assert "AMBIT_ENDPOINT_ABSTRACT" in source
    assert "context->ret < 0" in source
    assert "result_errno" in source
    assert "target_cgroup_id == cgroup_id" in source


def test_v02_collector_reuses_lifecycle_but_has_distinct_abi_and_map_names() -> None:
    shared = (SENSOR / "network_connect_qualification_collector_v01.c").read_text()
    wrapper = (SENSOR / "network_connect_qualification_collector_v02.c").read_text()

    assert "AMBIT_NETWORK_CONNECT_COLLECTOR_V02" in wrapper
    assert 'AMBIT_CONFIG_MAP "ambit_netq2_connect_config"' in shared
    assert "record->result_errno <= 4095U" in shared
    assert "record->remote_address_length" in shared
    assert "record->comm_length" in shared
    assert "any_nonzero(record->remote_address" in shared
    assert "record->remote_address[0] == (ambit_collector_u8)'/'" in shared


def test_v02_build_is_separate_reproducible_and_strict() -> None:
    source = (ROOT / "scripts/prepare_network_connect_qualification_v02.sh").read_text()

    assert source.startswith("#!/bin/sh\nset -eu\n")
    assert "network_connect_qualification_v02.bpf.c" in source
    assert "network_connect_qualification_collector_v02.c" in source
    assert "network_qualification_connect_workload_v02.c" in source
    assert "network_connect_denial_policy_v01.bpf.c" in source
    assert "network_connect_denial_policy_loader_v01.c" in source
    assert '-fdebug-prefix-map="$temporary_directory"=/ambit/build' in source
    assert '-fdebug-prefix-map="$project_root"=/ambit/source' in source
    assert "denial_policy_bpf_object_sha256=" in source
    assert "denial_policy_loader_sha256=" in source
    assert "-Wall -Wextra -Werror -pedantic" in source
    assert "schema=ambit.network-connect-qualification-build/v0.2" in source


def test_permission_denial_policy_is_separate_and_cgroup_scoped() -> None:
    bpf_source = (SENSOR / "network_connect_denial_policy_v01.bpf.c").read_text()
    loader_source = (SENSOR / "network_connect_denial_policy_loader_v01.c").read_text()

    assert 'SEC("cgroup/connect4")' in bpf_source
    assert "deny_ipv4_tcp_loopback_connect_v01" in bpf_source
    assert "context->user_family" in bpf_source
    assert "context->type == AMBIT_SOCK_STREAM" in bpf_source
    assert "context->protocol == AMBIT_IPPROTO_TCP" in bpf_source
    assert "context->user_ip4" in bpf_source
    assert "return 0" in bpf_source
    assert "bpf_program__attach_cgroup" in loader_source
    assert "bpf_link__destroy" in loader_source
    assert 'write_all(ready_fd, "1", 1U)' in loader_source
