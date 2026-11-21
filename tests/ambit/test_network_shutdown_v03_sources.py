from __future__ import annotations

from pathlib import Path
from dataclasses import replace
import subprocess

import pytest

from src.ambit.network_bind_qualification_linux_v03 import (
    NetworkSocketQualificationLinuxV03Configuration,
    qualification_cell,
)
from src.ambit.schemas.network_sensor_qualification import NetworkQualificationProfile


ROOT = Path(__file__).resolve().parents[2]
SENSOR = ROOT / "src/ambit/sensors/network"


def test_listener_shutdown_roundtrips_with_its_local_socket_and_no_remote():
    from src.ambit.network_connect_qualification_capture import build_network_socket_operation_stream
    from src.ambit.network_operation_normalizer import normalize_network_operations
    from src.ambit.network_socket_operation_v03 import (
        NetworkSocketListenerShutdownRecordV01, encode_network_socket_listener_shutdown_record_v01,
    )
    from src.ambit.network_socket_record_decoder import decode_network_socket_record
    from src.ambit.schemas.network_sensor_records import NetworkOperation
    from src.ambit.storage.jsonl_network_operations import decode_network_operation_record, encode_network_operation_record
    from src.ambit.storage.jsonl_network_sensor_records import decode_network_sensor_record, encode_network_sensor_record
    from tests.ambit.test_network_connect_qualification_capture import terminal
    from tests.ambit.test_network_sensor_records import context
    from tests.ambit.test_network_socket_operation_v03 import ipv4, record

    fields = dict(record().__dict__, operation=NetworkOperation.SHUTDOWN, local_endpoint=ipv4(4444),
                  remote_endpoint=None, result_errno=0, bytes_transferred=None)
    value = NetworkSocketListenerShutdownRecordV01(**fields)
    wire = encode_network_socket_listener_shutdown_record_v01(value)
    assert wire[:4] == b'\x03\x00\x04\x00'
    assert decode_network_socket_record(wire) == value
    stream = build_network_socket_operation_stream(replace(context(), target_cgroup_id=30, started_boot_ns=1),
                                                   wire, terminal())
    event = stream[2]
    assert decode_network_sensor_record(encode_network_sensor_record(event)) == event
    operation, = normalize_network_operations(run_id='listener', artifact_id='raw', records=stream)
    assert operation.local_endpoint.endpoint.port == 4444
    assert operation.remote_endpoint is None
    assert operation.native_errno == 0
    assert operation.envelope.producer_version == '0.4'
    assert decode_network_operation_record(encode_network_operation_record(operation)) == operation
    for change in ({'remote_endpoint': ipv4(4444)}, {'local_endpoint': None}, {'result_errno': 107},
                   {'bytes_transferred': 0}, {'operation': NetworkOperation.CONNECT}):
        with pytest.raises(ValueError):
            replace(value, **change)


def test_missing_shutdown_peer_diagnostic_keeps_kernel_state_and_outcome(tmp_path):
    from tests.ambit.test_network_socket_endpoint_replacement import function

    source = (SENSOR / "network_socket_listen_accept_v03.bpf.c").read_text()
    helper = function(source, 'shutdown_peer_context_key')
    emit = function(source, 'emit')
    assert 'note_peer_context(shutdown_peer_context_key(pending, detail, context->ret))' in emit
    path = tmp_path / 'shutdown.c'
    path.write_text('''#include <assert.h>
#include <stdint.h>
#undef __always_inline
#define __always_inline inline
typedef uint32_t ambit_netop3_u32;
struct pending_v03 { unsigned peer_absence_verified; };
struct detail_v03 { unsigned family, sock_state, destination_port_present; };
''' + helper + '''
int main(void) {
    struct pending_v03 p = {0};
    struct detail_v03 d = {.family=2, .sock_state=7, .destination_port_present=1};
    assert(shutdown_peer_context_key(&p, &d, -107L) == 0xa020706bU);
    d.family=1;d.sock_state=10;d.destination_port_present=0;p.peer_absence_verified=1;
    assert(shutdown_peer_context_key(&p, &d, 0L) == 0xc010a000U);
    return 0;
}
''')
    executable = tmp_path / 'shutdown'
    subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-pedantic',
                    str(path), '-o', str(executable)], check=True)
    subprocess.run([str(executable)], check=True)


def test_native_listener_gate_requires_a_bound_listening_socket_and_success(tmp_path):
    from tests.ambit.test_network_socket_endpoint_replacement import function

    source = (SENSOR / 'network_socket_listen_accept_v03.bpf.c').read_text()
    path = tmp_path / 'listener.c'
    path.write_text('''#include <assert.h>
#undef __always_inline
#define __always_inline inline
#define AF_INET_V03 2U
#define AF_INET6_V03 10U
#define TCP_V03 6U
#define TCP_LISTEN_STATE_V03 10U
#define OP_SHUTDOWN_V03 7U
struct pending_v03 { unsigned operation; struct { unsigned family, port; } local, remote; };
struct detail_v03 { unsigned family, transport, sock_state, destination_port_present; };
''' + function(source, 'listener_shutdown') + '''
int main(void) {
    struct pending_v03 p = {.operation=7, .local={2,4444}};
    struct detail_v03 d = {.family=2, .transport=6, .sock_state=10};
    assert(listener_shutdown(&p, &d, 0));
    assert(!listener_shutdown(&p, &d, -107));
    p.local.port=0;assert(!listener_shutdown(&p, &d, 0));p.local.port=4444;
    d.sock_state=1;assert(!listener_shutdown(&p, &d, 0));d.sock_state=10;
    d.destination_port_present=1;assert(!listener_shutdown(&p, &d, 0));d.destination_port_present=0;
    p.remote.family=2;assert(!listener_shutdown(&p, &d, 0));p.remote.family=0;
    d.transport=17;assert(!listener_shutdown(&p, &d, 0));
    return 0;
}
''')
    executable = tmp_path / 'listener'
    subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-pedantic',
                    str(path), '-o', str(executable)], check=True)
    subprocess.run([str(executable)], check=True)


def test_socket_executor_accepts_shutdown_profile(tmp_path: Path) -> None:
    profile = NetworkQualificationProfile.SHUTDOWN_IPV4_TCP
    configuration = NetworkSocketQualificationLinuxV03Configuration(
        collector=tmp_path / "collector",
        bpf_object=tmp_path / "sensor.bpf.o",
        workload=tmp_path / "workload",
        cgroup_probe=tmp_path / "probe",
        cgroup_parent=Path("/sys/fs/cgroup"),
        output_directory=tmp_path / "output",
        cluster_name="white-lion",
        profile=profile,
    )
    configuration.validate()
    assert qualification_cell(profile).cell_id == "shutdown-ipv4-tcp-r1"


def test_shutdown_bpf_owns_only_connect_and_shutdown_join() -> None:
    source = (SENSOR / "network_socket_shutdown_v03.bpf.c").read_text()
    shared_lifecycle = (SENSOR / "network_socket_listen_accept_v03.bpf.c").read_text()
    for section in (
        "sys_enter_connect",
        "security_socket_connect",
        "sys_exit_connect",
        "sys_enter_shutdown",
        "security_socket_shutdown",
        "sys_exit_shutdown",
    ):
        assert section in source
    assert "AMBIT_NETOP3_EXCLUDE_SERVER_HOOKS" in source
    # The shutdown translation unit obtains the shared socket-state maps by
    # including the lifecycle implementation; it must not duplicate a map
    # declaration in its thin connect/shutdown wrapper.
    assert '#include "network_socket_listen_accept_v03.bpf.c"' in source
    assert "ambit_netop3_lifecycle_connected" in shared_lifecycle
    assert "OP_CONNECT_V03" in source
    assert "OP_SHUTDOWN_V03" in source
    assert "bpf_map_lookup_elem(" in source
    assert "&ambit_netop3_lifecycle_connected" not in source
    assert "return matched() ? remember_detail(socket) : 0;" in source
    assert "restore_connected_peer(pending, &detail)" in shared_lifecycle


def test_shutdown_workload_records_connect_and_shutdown_truth() -> None:
    source = (SENSOR / "network_qualification_shutdown_workload_v03.c").read_text()
    assert "connect(client" in source
    assert "shutdown(client, SHUT_RDWR)" in source
    assert '\"operation\\\":\\\"connect' in source
    assert '\"operation\\\":\\\"shutdown' in source
    assert "SO_COOKIE" in source


def test_shutdown_build_and_launcher_freeze_all_inputs() -> None:
    build = (ROOT / "scripts/prepare_network_shutdown_v03.sh").read_text()
    playbook = (ROOT / "deploy/ansible/network_shutdown_qualification_v03.yml").read_text()
    collector = (SENSOR / "network_socket_shutdown_collector_v03.c").read_text()
    assert "AMBIT_NETWORK_SOCKET_SHUTDOWN_COLLECTOR_V03" in collector
    assert "-Wall -Wextra -Werror -pedantic" in build
    assert "network_socket_shutdown_v03.bpf.c" in build
    assert "network_qualification_shutdown_workload_v03.c" in build
    assert "shutdown-ipv4-tcp" in playbook
    assert "ansible_play_hosts_all | length == 1" in playbook
    assert "checksum_algorithm: sha256" in playbook
    assert "SHA256SUMS.root" in playbook
    assert "src.ambit.network_shutdown_qualification_linux_v03_cli" in playbook
