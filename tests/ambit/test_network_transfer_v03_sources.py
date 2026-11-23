from __future__ import annotations

from pathlib import Path
import shutil
import subprocess

import pytest

from src.ambit.network_bind_qualification_linux_v03 import (
    NetworkSocketQualificationLinuxV03Configuration,
    qualification_cell,
)
from src.ambit.schemas.network_sensor_qualification import NetworkQualificationProfile


ROOT = Path(__file__).resolve().parents[2]
SENSOR = ROOT / "src/ambit/sensors/network"
TRANSFER_PROFILES = (
    NetworkQualificationProfile.TRANSFER_IPV4_UDP,
    NetworkQualificationProfile.TRANSFER_IPV6_UDP,
    NetworkQualificationProfile.TRANSFER_UNIX_DATAGRAM_PATHNAME,
    NetworkQualificationProfile.TRANSFER_UNIX_DATAGRAM_ABSTRACT,
    NetworkQualificationProfile.TRANSFER_UNIX_DATAGRAM_UNNAMED,
)


@pytest.mark.parametrize("profile", TRANSFER_PROFILES)
def test_socket_executor_accepts_transfer_profiles(
    tmp_path: Path, profile: NetworkQualificationProfile
) -> None:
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
    assert qualification_cell(profile).cell_id == f"{profile.value}-r1"


def test_transfer_bpf_joins_send_receive_and_counts_bytes() -> None:
    source = (SENSOR / "network_socket_transfer_v03.bpf.c").read_text()
    lifecycle = (SENSOR / "network_socket_listen_accept_v03.bpf.c").read_text()
    for section in (
        "sys_enter_sendto",
        "sys_enter_connect",
        "security_socket_connect",
        "sys_exit_connect",
        "sys_enter_sendmsg",
        "security_socket_sendmsg",
        "sys_exit_sendto",
        "sys_exit_sendmsg",
        "sys_enter_recvfrom",
        "sys_enter_recvmsg",
        "security_socket_recvmsg",
        "sys_exit_recvfrom",
        "sys_exit_recvmsg",
    ):
        assert section in source
    assert "OP_SEND_V03" in source
    assert "on_enter_connect_for_transfer_v03" in source
    assert "ambit_netop3_transfer_connect_pending" in source
    assert "ambit_netop3_transfer_connect_verified" in source
    assert "ambit_netop3_lifecycle_socketpair_pending" in lifecycle
    assert "ambit_netop3_lifecycle_socketpair_verified" in lifecycle
    assert "AF_UNIX_V03" in lifecycle
    assert "without emitting duplicate connect" in source
    assert "OP_RECEIVE_V03" in source
    assert "message_name_from_user" in source
    assert "receive_message" in source
    for section in (
        "sys_enter_socketpair",
        "security_socket_socketpair",
        "sys_exit_socketpair",
    ):
        assert section in lifecycle
    assert "ambit_netop3_lifecycle_connected" in lifecycle
    assert "output->bytes_transferred" in lifecycle
    assert "output->has_bytes_transferred" in lifecycle
    collector = (SENSOR / "network_connect_qualification_collector_v01.c").read_text()
    assert "record->operation == 5U" in collector
    assert "record->operation == 6U" in collector
    assert "record->transport_protocol == 17U" in collector
    assert "record->transport_protocol == 2U" in collector
    assert "rejected record abi=" in collector
    assert "local={family=%u,kind=%u,port=%u,length=%u}" in collector
    assert "remote={family=%u,kind=%u,port=%u,length=%u}" in collector
    assert "loss-detail detail_capture_failures=" in collector
    assert "entry_capture_failures" in collector
    assert "detail_unsupported_family" in collector
    assert "peer_connected_state_misses" in collector
    assert (
        'report_family_counts(unsupported_families_fd, "unsupported-family")'
        in collector
    )
    assert '"connect-recovery-family"' in collector
    assert "family == AF_NETLINK_V03" in lifecycle
    assert "NETLINK_RAW_V03" in lifecycle
    assert "decorate_netlink_endpoint" in lifecycle
    assert "socket->sk->sk_protocol" in lifecycle
    assert "skc_protocol" not in lifecycle
    assert "struct user_msghdr_name_v03" in lifecycle
    assert "pending->peer_message" in lifecycle
    assert "Never let those hooks create a detail record" in lifecycle
    assert "Count it after the LSM hook" in lifecycle
    assert "if (pending == 0 || detail == 0)" in lifecycle
    assert "family == 16U" in collector
    assert "transport == 3U || transport == 4U" in collector
    assert "struct bpf_link *links[64]" in collector


def test_rejected_socket_types_have_bounded_diagnostics_and_stay_losses():
    source = (SENSOR / "network_socket_listen_accept_v03.bpf.c").read_text()
    collector = (SENSOR / "network_connect_qualification_collector_v01.c").read_text()
    capture = source.split("static __always_inline int remember_detail(", 1)[1].split("\n}", 1)[0]
    assert capture.count("note_unsupported_socket_type(pending, family,") == 2
    assert capture.count("count->detail_unsupported_socket_type++;") == 2
    diagnostic = source.split("void note_unsupported_socket_type(", 1)[1].split("\n}", 1)[0]
    for field in ("family", "socket_type", "protocol", "operation", "pid", "tgid", "cgroup_id", "entry_boot_ns"):
        assert "." + field + " =" in diagnostic
    assert "BPF_NOEXIST" in diagnostic
    assert "unsupported-type-summary" in collector and "unreported=" in collector
    assert 'report_unsupported_types(unsupported_types_fd, counts.detail_unsupported_socket_type)' in collector


@pytest.mark.parametrize('call,operation', [('read', 'OP_RECEIVE_V03'),
    ('readv', 'OP_RECEIVE_V03'), ('write', 'OP_SEND_V03'), ('writev', 'OP_SEND_V03')])
def test_descriptor_io_requires_socket_hook_before_emission(call, operation):
    source = (SENSOR / 'network_socket_transfer_v03.bpf.c').read_text()
    entry = source.split(f'int on_enter_{call}_v03(', 1)[1].split('\n}', 1)[0]
    leave = source.split(f'int on_exit_{call}_v03(', 1)[1].split('\n}', 1)[0]
    assert f'begin_descriptor_transfer(context, {operation})' in entry
    assert 'finish_transfer(context)' in leave
    assert 'return matched() ? emit(context) : 0;' in source
    assert f'SEC("tracepoint/syscalls/sys_enter_{call}")' in source
    assert f'SEC("tracepoint/syscalls/sys_exit_{call}")' in source
    lifecycle = (SENSOR / 'network_socket_listen_accept_v03.bpf.c').read_text()
    emit = lifecycle.split('static __always_inline int emit(', 1)[1]
    assert 'if (pending == 0 || detail == 0)' in emit


def test_descriptor_io_uses_socket_file_operations_not_nested_kernel_network_io():
    source = (SENSOR / 'network_socket_transfer_v03.bpf.c').read_text()
    for direction, operation in [('read', 'OP_RECEIVE_V03'), ('write', 'OP_SEND_V03')]:
        body = source.split(f'int BPF_PROG(on_socket_{direction}_iter_v03,', 1)[1].split('\n}', 1)[0]
        assert f'remember_descriptor_socket(iocb, {operation})' in body
        assert '(void)ctx;' in body
        assert f'SEC("fentry/sock_{direction}_iter")' in source
    for direction in ('sendmsg', 'recvmsg'):
        body = source.split(f'int BPF_PROG(on_security_{direction}_v03,', 1)[1].split('\n}', 1)[0]
        assert 'remember_message_socket(socket)' in body
    guard = source.split('static __always_inline int remember_message_socket(', 1)[1].split('\n}', 1)[0]
    assert 'pending->descriptor_io_candidate != 0U' in guard
    assert 'return 0;' in guard
    detail = source.split('static __always_inline int remember_descriptor_socket(', 1)[1].split('\n}', 1)[0]
    assert 'bpf_sock_from_file(iocb->ki_filp)' in detail
    assert 'private_data' not in detail
    assert 'pending->operation != operation' in detail


def test_socket_witness_guards_execute_without_admitting_nested_nfs_io(tmp_path):
    compiler = shutil.which('cc')
    if compiler is None:
        pytest.skip('C compiler unavailable')
    source = (SENSOR / 'network_socket_transfer_v03.bpf.c').read_text()
    bodies = '\n'.join('static inline int ' + name + '(' +
        source.split('static __always_inline int ' + name + '(', 1)[1].split('\n}', 1)[0] + '\n}'
        for name in ('remember_message_socket', 'remember_descriptor_socket'))
    unit = tmp_path / 'witness.c'
    unit.write_text('''#include <stdint.h>
typedef uint32_t ambit_netop3_u32;
typedef uint16_t ambit_netop3_u16;
struct pending_v03 { unsigned descriptor_io_candidate, operation; };
struct socket { int token; };
struct file { void *private_data; };
struct kiocb { struct file *ki_filp; };
struct ambit_network_socket_operation_counters_v03 { unsigned pending_update_failures,entry_capture_failures; };
static struct ambit_network_socket_operation_counters_v03 counter;
static struct ambit_network_socket_operation_counters_v03 *counts(void) { return &counter; }
#define BPF_ANY 0
static struct pending_v03 pending;
static int ambit_netop3_lifecycle_pending, ambit_netop3_descriptor_candidates, present = 1, in_scope = 1, witnessed;
static struct socket *seen;
static int helper_calls, no_socket;
static struct file *helper_file;
static struct socket *bpf_sock_from_file(struct file *file) {
    helper_calls++; helper_file = file;
    return no_socket ? 0 : file->private_data;
}
static int matched(void) { return in_scope; }
static uint64_t bpf_get_current_pid_tgid(void) { return 9; }
static void *bpf_map_lookup_elem(const void *map, const void *key) {
    (void)map; (void)key; return present ? &pending : 0;
}
/* This fixture checks hook guards; candidate/admitted map state transitions
 * are exercised separately by test_network_descriptor_candidates.py. */
static int bpf_map_update_elem(const void *map,const void *key,const void *value,int flags) {
    (void)map;(void)key;(void)value;(void)flags;return 0;
}
static int bpf_map_delete_elem(const void *map,const void *key) { (void)map;(void)key;return 0; }
static int remember_detail(struct socket *socket) { witnessed++; seen = socket; return 0; }
''' + bodies + '''
int main(void) {
    struct socket actual = {1}, nfs = {2};
    struct file file = {&actual}; struct kiocb io = {&file};
    pending.descriptor_io_candidate = 1; pending.operation = 5;
    remember_message_socket(&nfs); if (witnessed) return 1;
    remember_descriptor_socket(&io, 6); if (witnessed) return 2;
    remember_descriptor_socket(&io, 5); if (witnessed != 1 || seen != &actual) return 3;
    if (helper_calls != 1 || helper_file != &file) return 8;
    remember_message_socket(&actual); if (witnessed != 1) return 4;
    pending.descriptor_io_candidate = 0;
    remember_descriptor_socket(&io, 5); if (witnessed != 1) return 5;
    remember_message_socket(&actual); if (witnessed != 2) return 6;
    present = 0; remember_descriptor_socket(&io, 5); remember_message_socket(&nfs);
    if (witnessed != 2) return 7;
    present = 1; in_scope = 0; pending.descriptor_io_candidate = 1;
    remember_descriptor_socket(&io, 5); remember_message_socket(&nfs);
    if (witnessed != 2 || helper_calls != 1) return 9;
    in_scope = 1; no_socket = 1;
    remember_descriptor_socket(&io, 5);
    /* A null helper result must reach the existing missing-socket loss path,
     * never fall back to untyped private_data or a cached descriptor. */
    if (witnessed != 3 || seen != 0 || helper_calls != 2) return 10;
    io.ki_filp = 0;
    remember_descriptor_socket(&io, 5);
    if (witnessed != 4 || seen != 0 || helper_calls != 2) return 11;
    remember_descriptor_socket(0, 5);
    return witnessed != 5 || seen != 0 || helper_calls != 2;
}
''')
    binary = tmp_path / 'witness'
    result = subprocess.run([compiler, '-std=c11', '-Wall', '-Wextra', '-Werror',
        '-pedantic', str(unit), '-o', str(binary)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert subprocess.run([str(binary)], check=False).returncode == 0


def test_peerless_transfers_reuse_connected_endpoint_or_preserve_absence() -> None:
    lifecycle = (SENSOR / "network_socket_listen_accept_v03.bpf.c").read_text()
    send_source = (SENSOR / "network_socket_transfer_v03.bpf.c").read_text()
    collector_source = (
        SENSOR / "network_connect_qualification_collector_v01.c"
    ).read_text()
    assert "A receive can be" in lifecycle
    assert "complete without a remote endpoint" in lifecycle
    assert "restore_connected_peer(pending, &detail)" in lifecycle
    assert "&ambit_netop3_lifecycle_connected" not in send_source
    assert "record->operation == 6U" in collector_source
    assert (
        "record->transport_protocol, record->operation == 6U"
        in collector_source
    )


def test_socketpair_and_failed_receive_reuse_verified_unix_peer_state() -> None:
    lifecycle = (SENSOR / "network_socket_listen_accept_v03.bpf.c").read_text()
    assert "on_enter_socketpair_v03" in lifecycle
    assert "on_security_socketpair_v03" in lifecycle
    assert "on_exit_socketpair_v03" in lifecycle
    assert "socketpair is represented only after the LSM hook" in lifecycle
    assert "pending->operation == OP_RECEIVE_V03 && context->ret < 0" in lifecycle
    assert "failed receive has no trustworthy user peer buffer" in lifecycle


def test_inherited_connected_peers_are_derived_at_the_socket_security_hook() -> None:
    lifecycle = (SENSOR / "network_socket_listen_accept_v03.bpf.c").read_text()
    shutdown = (SENSOR / "network_socket_shutdown_v03.bpf.c").read_text()
    assert "endpoint_from_kernel_connected_peer" in lifecycle
    assert "endpoint_from_kernel_inet_peer" in lifecycle
    assert "endpoint_from_kernel_netlink_peer" in lifecycle
    assert "struct unix_sock" in lifecycle
    assert "struct unix_address" in lifecycle
    assert "struct netlink_sock" in lifecycle
    assert "bpf_probe_read_kernel(&peer, sizeof(peer), &unix_socket->peer)" in lifecycle
    assert "bpf_probe_read_kernel(&address, sizeof(address), &unix_peer->addr)" in lifecycle
    assert "bpf_probe_read_kernel(&size, sizeof(size), &address->len)" in lifecycle
    assert "NETLINK_CONNECTED_V03" in lifecycle
    assert "&netlink_socket->dst_portid" in lifecycle
    assert "&netlink_socket->dst_group" in lifecycle
    assert "group_index > 32U" in lifecycle
    assert "1U << (group_index - 1U)" in lifecycle
    assert "endpoint_from_kernel_connected_peer(&pending->remote, socket->sk)" in lifecycle
    assert "pending->operation == OP_SHUTDOWN_V03" in lifecycle
    assert "pending->remote.family == 0U" in lifecycle
    assert "return matched() ? remember_detail(socket) : 0;" in shutdown


def test_unverified_syscall_candidates_do_not_create_join_loss() -> None:
    lifecycle = (SENSOR / "network_socket_listen_accept_v03.bpf.c").read_text()
    assert "if (pending == 0 && detail != 0)" in lifecycle
    assert "A syscall exit without socket-hook detail is not an observed operation" in lifecycle


def test_connect_entry_failures_are_charged_only_after_socket_verification() -> None:
    lifecycle = (SENSOR / "network_socket_listen_accept_v03.bpf.c").read_text()
    shutdown = (SENSOR / "network_socket_shutdown_v03.bpf.c").read_text()
    assert "ambit_netop3_u8 entry_capture_failed;" in lifecycle
    assert "if (pending->entry_capture_failed != 0U)" in lifecycle
    assert "pending->entry_capture_failed = 1U;" in shutdown
    entry = shutdown.split('int on_enter_connect_v03(', 1)[1].split('\n}', 1)[0]
    hook = shutdown.split('int BPF_PROG(on_security_connect_v03,', 1)[1].split('\n}', 1)[0]
    assert 'connect_address_from_user(pending,' in entry
    assert "candidate entry failure" in shutdown
    assert "endpoint_from_kernel_address" in lifecycle
    assert "bpf_probe_read_kernel(&family, sizeof(family), address)" in lifecycle
    assert "bpf_probe_read_kernel(scratch->raw, 16U, address)" in lifecycle
    assert "bpf_probe_read_kernel(scratch->raw, 28U, address)" in lifecycle
    assert "bpf_probe_read_kernel(scratch->raw, 12U, address)" in lifecycle
    assert "bpf_probe_read_kernel(scratch->raw, sizeof(scratch->raw), address)" not in lifecycle
    assert "bpf_probe_read_user(&family, sizeof(family), address)" in lifecycle
    assert "bpf_probe_read_user(scratch->raw, 16U, address)" in lifecycle
    assert "bpf_probe_read_user(scratch->raw, 28U, address)" in lifecycle
    assert "bpf_probe_read_user(scratch->raw, 12U, address)" in lifecycle
    assert "bpf_probe_read_user(scratch->raw, sizeof(scratch->raw), address)" not in lifecycle
    # The dedicated connect dispatcher now distinguishes AF_UNSPEC from a
    # target address. Kernel recovery always overrides the earlier user bytes;
    # it must complete before socket verification charges any remaining loss.
    assert 'pending->entry_capture_failed = (length <= 0' in hook
    assert 'connect_address_from_kernel(pending, address, (ambit_netop3_u32)length) != 0) ? 1U : 0U;' in hook
    assert hook.index('connect_address_from_kernel(') < hook.index('return remember_detail(socket)')
    assert "verified connect endpoint recovery" in shutdown
    assert "This diagnostic never clears the loss gate." in shutdown
    assert "note_connect_recovery_family(family);" in shutdown
    assert "note_connect_recovery_length((ambit_netop3_u32)length);" in shutdown
    assert "note_unsupported_family(family);" in shutdown
    assert "ambit_netop3_lifecycle_connect_recovery_lengths" in lifecycle


def test_connect_recovery_diagnostics_report_family_and_length() -> None:
    collector = (SENSOR / "network_connect_qualification_collector_v01.c").read_text()
    assert '"ambit_netop3_lifecycle_connect_recovery_families"' in collector
    assert '"ambit_netop3_lifecycle_connect_recovery_lengths"' in collector
    assert '"connect-recovery-family"' in collector
    assert '"connect-recovery-length"' in collector
    assert '"%s: %s length=%u count=%llu\\n"' in collector


def test_fixed_width_sockaddr_decoders_accept_larger_logical_lengths() -> None:
    lifecycle = (SENSOR / "network_socket_listen_accept_v03.bpf.c").read_text()
    user_decoder = lifecycle.split(
        "static __always_inline int endpoint_from_user(", 1
    )[1].split("static __always_inline int endpoint_from_kernel_address(", 1)[0]
    kernel_decoder = lifecycle.split(
        "static __always_inline int endpoint_from_kernel_address(", 1
    )[1].split("static __always_inline int endpoint_from_kernel_unix_peer(", 1)[0]

    for decoder in (user_decoder, kernel_decoder):
        initial_guard = decoder.split("__builtin_memset(endpoint", 1)[0]
        unix_branch = decoder.split("if (family != AF_UNIX_V03)", 1)[1]
        assert "size > sizeof(scratch->raw)" not in initial_guard
        assert "size > sizeof(scratch->raw)" in unix_branch
        assert "family == AF_INET_V03 && size >= 16U" in decoder
        assert "family == AF_INET6_V03 && size >= 28U" in decoder
        assert "family == AF_NETLINK_V03 && size >= 12U" in decoder


def test_accept_preserves_peer_endpoint_for_later_server_transfers() -> None:
    source = (SENSOR / "network_socket_listen_accept_v03.bpf.c").read_text()
    assert "struct connected_key_v03 accepted_key" in source
    assert ".socket_cookie = detail->socket_cookie" in source
    assert "&accepted_key, &pending->remote, BPF_ANY" in source


def test_transfer_workload_records_bind_send_receive_truth() -> None:
    source = (SENSOR / "network_qualification_transfer_workload_v03.c").read_text()
    assert "bind(" in source
    assert "sendto(" in source
    assert "recvfrom(" in source
    assert '\"operation\\\":\\\"bind' in source
    assert '\"operation\\\":\\\"send' in source
    assert '\"operation\\\":\\\"receive' in source
    assert "bytes_transferred" in source
    assert "SO_COOKIE" in source


def test_transfer_build_and_launcher_freeze_all_inputs() -> None:
    build = (ROOT / "scripts/prepare_network_transfer_v03.sh").read_text()
    playbook = (ROOT / "deploy/ansible/network_transfer_qualification_v03.yml").read_text()
    collector = (SENSOR / "network_socket_transfer_collector_v03.c").read_text()
    assert "AMBIT_NETWORK_SOCKET_TRANSFER_COLLECTOR_V03" in collector
    assert "-Wall -Wextra -Werror -pedantic" in build
    assert "network_socket_transfer_v03.bpf.c" in build
    assert "network_qualification_transfer_workload_v03.c" in build
    for profile in TRANSFER_PROFILES:
        assert profile.value in playbook
    assert "ansible_play_hosts_all | length == 1" in playbook
    assert "checksum_algorithm: sha256" in playbook
    assert "SHA256SUMS.root" in playbook
    assert "src.ambit.network_transfer_qualification_linux_v03_cli" in playbook
