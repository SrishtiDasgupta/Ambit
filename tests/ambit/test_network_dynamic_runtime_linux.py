from pathlib import Path

import pytest

from src.ambit.network_dynamic_runtime_linux import collector_command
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
