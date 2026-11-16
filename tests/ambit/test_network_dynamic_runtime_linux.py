from pathlib import Path

import pytest

from src.ambit.network_dynamic_runtime_linux import collector_command, collector_context
from tests.ambit.test_network_dynamic_runtime import configuration


@pytest.mark.parametrize("role", ["socket-connect-shutdown", "socket-lifecycle-transfer"])
def test_socket_argv_uses_opened_subtree_interface_without_child_id_list(role):
    config = configuration()
    assert collector_command(role, config, Path("/evidence"), 9) == (
        config["producers"][role]["collector"], config["producers"][role]["bpf_object"],
        config["target_cgroup"], "42", "/evidence/events.raw", "/evidence/terminal.json", "9")


def test_dns_argv_uses_dynamic_actor_capture_and_same_subtree():
    config = configuration()
    assert collector_command("dns", config, Path("/evidence"), 9) == (
        "/opt/ambit/dns", "/opt/ambit/dns.bpf.o", config["target_cgroup"], "42",
        "target-and-descendants", "53", "/evidence/events.raw", "/evidence/terminal.json", "9")


@pytest.mark.parametrize("descriptor", [0, 2, True, -1])
def test_rejects_unusable_readiness_descriptors(descriptor):
    with pytest.raises(ValueError, match="descriptor"):
        collector_command("dns", configuration(), Path("/evidence"), descriptor)


@pytest.mark.parametrize('role,drain', [('dns',25000), ('socket-connect-shutdown',100000),
                                     ('socket-lifecycle-transfer',100000)])
def test_shared_context_constructor_preserves_native_scope_and_operating_point(role, drain):
    config = configuration()
    context = collector_context(role, config, pid=123, uid=0, node_name='node4',
        boot_id='11111111-1111-4111-8111-111111111111', kernel_release='native-fixture',
        btf_sha256='b'*64, started=10)
    assert context.target_cgroup_id == 42
    assert context.target_cgroup_path == config['target_cgroup']
    assert context.scope_match.value == 'target_and_descendants'
    assert context.sensor_binary_sha256 == config['producers'][role]['collector_sha256']
    assert context.ring_buffer_capacity_bytes == 4194304
    assert context.drain_interval_microseconds == drain
    assert context.started_boot_ns == 10
