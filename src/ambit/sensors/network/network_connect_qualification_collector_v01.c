#define _POSIX_C_SOURCE 200809L

#include "../collector_record_output_v01.h"
#ifdef AMBIT_DELIVERY_BATCH_V01
#include "../collector_delivery_batch_v01.h"
#endif


#if defined(AMBIT_NETWORK_SOCKET_LISTEN_ACCEPT_COLLECTOR_V03) \
    || defined(AMBIT_NETWORK_SOCKET_TRANSFER_COLLECTOR_V03) \
    || defined(AMBIT_NETWORK_SOCKET_SHUTDOWN_COLLECTOR_V03) \
    || defined(AMBIT_NETWORK_SOCKET_CONNECT_STRESS_COLLECTOR_V03) \
    || defined(AMBIT_NETWORK_SOCKET_SCOPE_COLLECTOR_V03)
#include "network_socket_operation_abi_v03.h"
typedef ambit_netop3_u8 ambit_collector_u8;
typedef ambit_netop3_u16 ambit_collector_u16;
typedef ambit_netop3_u32 ambit_collector_u32;
typedef ambit_netop3_u64 ambit_collector_u64;
#define AMBIT_COLLECTOR_CONFIG ambit_network_socket_operation_config_v03
#define AMBIT_COLLECTOR_COUNTERS ambit_network_socket_operation_counters_v03
#define AMBIT_COLLECTOR_RECORD ambit_network_socket_operation_record_v03
#define AMBIT_COLLECTOR_ABI AMBIT_NETWORK_SOCKET_OPERATION_ABI_V03
#define AMBIT_COLLECTOR_RECORD_TYPE AMBIT_NETWORK_SOCKET_OPERATION_RECORD_V03
#define AMBIT_CONFIG_MAP "ambit_netop3_lifecycle_config"
#define AMBIT_COUNTS_MAP "ambit_netop3_lifecycle_counts"
#define AMBIT_EVENTS_MAP "ambit_netop3_lifecycle_events"
#if defined(AMBIT_NETWORK_SOCKET_CONNECT_STRESS_COLLECTOR_V03)
#define AMBIT_COLLECTOR_NAME "ambit-network-connect-stress-collector-v03"
#elif defined(AMBIT_NETWORK_SOCKET_SCOPE_COLLECTOR_V03)
#define AMBIT_COLLECTOR_NAME "ambit-network-scope-collector-v03"
#elif defined(AMBIT_NETWORK_SOCKET_SHUTDOWN_COLLECTOR_V03)
#define AMBIT_COLLECTOR_NAME "ambit-network-shutdown-collector-v03"
#elif defined(AMBIT_NETWORK_SOCKET_TRANSFER_COLLECTOR_V03)
#define AMBIT_COLLECTOR_NAME "ambit-network-transfer-collector-v03"
#else
#define AMBIT_COLLECTOR_NAME "ambit-network-listen-accept-collector-v03"
#endif
#define AMBIT_COLLECTOR_ATTACH_ALL 1
#define AMBIT_COLLECTOR_HAS_V03_LOSS_DETAILS 1
#define AMBIT_COLLECTOR_HAS_V03_UNSUPPORTED_FAMILY_MAP 1
#elif defined(AMBIT_NETWORK_SOCKET_COLLECTOR_V03)
#include "network_socket_operation_abi_v03.h"
typedef ambit_netop3_u8 ambit_collector_u8;
typedef ambit_netop3_u16 ambit_collector_u16;
typedef ambit_netop3_u32 ambit_collector_u32;
typedef ambit_netop3_u64 ambit_collector_u64;
#define AMBIT_COLLECTOR_CONFIG ambit_network_socket_operation_config_v03
#define AMBIT_COLLECTOR_COUNTERS ambit_network_socket_operation_counters_v03
#define AMBIT_COLLECTOR_RECORD ambit_network_socket_operation_record_v03
#define AMBIT_COLLECTOR_ABI AMBIT_NETWORK_SOCKET_OPERATION_ABI_V03
#define AMBIT_COLLECTOR_RECORD_TYPE AMBIT_NETWORK_SOCKET_OPERATION_RECORD_V03
#define AMBIT_CONFIG_MAP "ambit_netop3_bind_config"
#define AMBIT_COUNTS_MAP "ambit_netop3_bind_counts"
#define AMBIT_EVENTS_MAP "ambit_netop3_bind_events"
#define AMBIT_ENTRY_PROGRAM "on_sys_enter_bind_v03"
#define AMBIT_FENTRY_PROGRAM "on_security_socket_bind_v03"
#define AMBIT_EXIT_PROGRAM "on_sys_exit_bind_v03"
#define AMBIT_ENTRY_TRACEPOINT "sys_enter_bind"
#define AMBIT_EXIT_TRACEPOINT "sys_exit_bind"
#define AMBIT_COLLECTOR_NAME "ambit-network-socket-collector-v03"
#define AMBIT_COLLECTOR_HAS_V03_LOSS_DETAILS 1
#elif defined(AMBIT_NETWORK_CONNECT_COLLECTOR_V02)
#include "connect_qualification_abi_v02.h"
typedef ambit_netq2_u8 ambit_collector_u8;
typedef ambit_netq2_u32 ambit_collector_u32;
typedef ambit_netq2_u64 ambit_collector_u64;
#define AMBIT_COLLECTOR_CONFIG ambit_network_connect_qualification_config_v02
#define AMBIT_COLLECTOR_COUNTERS ambit_network_connect_qualification_counters_v02
#define AMBIT_COLLECTOR_RECORD ambit_network_connect_qualification_record_v02
#define AMBIT_COLLECTOR_ABI AMBIT_NETWORK_CONNECT_QUALIFICATION_ABI_V02
#define AMBIT_COLLECTOR_RECORD_TYPE AMBIT_NETWORK_CONNECT_QUALIFICATION_RECORD_V02
#define AMBIT_CONFIG_MAP "ambit_netq2_connect_config"
#define AMBIT_COUNTS_MAP "ambit_netq2_connect_counts"
#define AMBIT_EVENTS_MAP "ambit_netq2_connect_events"
#define AMBIT_ENTRY_PROGRAM "on_sys_enter_connect_v02"
#define AMBIT_FENTRY_PROGRAM "on_security_socket_connect_v02"
#define AMBIT_EXIT_PROGRAM "on_sys_exit_connect_v02"
#define AMBIT_ENTRY_TRACEPOINT "sys_enter_connect"
#define AMBIT_EXIT_TRACEPOINT "sys_exit_connect"
#define AMBIT_COLLECTOR_NAME "ambit-network-connect-qualification-collector-v02"
#else
#include "connect_qualification_abi_v01.h"
typedef ambit_netq_u8 ambit_collector_u8;
typedef ambit_netq_u32 ambit_collector_u32;
typedef ambit_netq_u64 ambit_collector_u64;
#define AMBIT_COLLECTOR_CONFIG ambit_network_connect_qualification_config_v01
#define AMBIT_COLLECTOR_COUNTERS ambit_network_connect_qualification_counters_v01
#define AMBIT_COLLECTOR_RECORD ambit_network_connect_qualification_record_v01
#define AMBIT_COLLECTOR_ABI AMBIT_NETWORK_CONNECT_QUALIFICATION_ABI_V01
#define AMBIT_COLLECTOR_RECORD_TYPE AMBIT_NETWORK_CONNECT_QUALIFICATION_RECORD_V01
#define AMBIT_CONFIG_MAP "ambit_netq_connect_config"
#define AMBIT_COUNTS_MAP "ambit_netq_connect_counts"
#define AMBIT_EVENTS_MAP "ambit_netq_connect_events"
#define AMBIT_ENTRY_PROGRAM "on_sys_enter_connect"
#define AMBIT_FENTRY_PROGRAM "on_security_socket_connect"
#define AMBIT_EXIT_PROGRAM "on_sys_exit_connect"
#define AMBIT_ENTRY_TRACEPOINT "sys_enter_connect"
#define AMBIT_EXIT_TRACEPOINT "sys_exit_connect"
#define AMBIT_COLLECTOR_NAME "ambit-network-connect-qualification-collector-v01"
#endif

#include <bpf/bpf.h>
#include <bpf/libbpf.h>

#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#if defined(AMBIT_NETWORK_UNIX_PATH_CONTEXT_V01)
#define AMBIT_FRAME_SIZE(record) sizeof(struct ambit_network_socket_operation_record_v04)
#define AMBIT_FRAME_ABI AMBIT_NETWORK_SOCKET_OPERATION_ABI_V04
#endif

#if defined(AMBIT_NETWORK_SOCKET_SUBTREE_COLLECTOR)
#include <linux/magic.h>
#include <sys/vfs.h>
#if defined(AMBIT_NETWORK_SOCKET_SCOPE_COLLECTOR_V03)
#error "subtree and frozen scope-set collectors are mutually exclusive"
#endif
#endif

/*
 * This is deliberately a qualification collector, not the eventual general
 * network collector.  The v0.1 build admits only successful IPv4/TCP records;
 * the separately named v0.2 build admits its versioned connect record forms.
 * Both preserve admitted ABI bytes verbatim.
 */
struct output_state {
#ifdef AMBIT_DELIVERY_BATCH_V01
    struct ambit_delivery_batch_v01 delivery;
#endif

    int descriptor;
    ambit_collector_u64 records_received;
    ambit_collector_u64 records_written;
    ambit_collector_u64 abi_records_rejected;
    ambit_collector_u64 write_failures;
};

static volatile sig_atomic_t stopping = 0;

static void request_stop(int signal_number)
{
    (void)signal_number;
    stopping = 1;
}

static int canonical_absolute_path(const char *value)
{
    const char *component;
    const char *cursor;

    if (value == NULL || value[0] != '/' || value[1] == '\0')
        return 0;
    component = value + 1;
    for (cursor = component; ; ++cursor) {
        if (*cursor != '/' && *cursor != '\0')
            continue;
        if (cursor == component
            || (cursor - component == 1 && component[0] == '.')
            || (cursor - component == 2 && component[0] == '.'
                && component[1] == '.'))
            return 0;
        if (*cursor == '\0')
            return 1;
        component = cursor + 1;
    }
}

static int parse_u64(const char *text, ambit_collector_u64 *result)
{
    char *end = NULL;
    unsigned long long value;

    if (text == NULL || text[0] == '\0' || text[0] == '-')
        return -1;
    errno = 0;
    value = strtoull(text, &end, 10);
    if (errno != 0 || end == text || *end != '\0' || value == 0U)
        return -1;
    *result = (ambit_collector_u64)value;
    return 0;
}

static int parse_fd(const char *text, int *result)
{
    ambit_collector_u64 value;

    if (parse_u64(text, &value) != 0 || value > INT_MAX)
        return -1;
    *result = (int)value;
    return 0;
}

static int write_all(int descriptor, const void *data, size_t size)
{
    const unsigned char *cursor = data;

    while (size > 0U) {
        ssize_t written = write(descriptor, cursor, size);

        if (written < 0 && errno == EINTR)
            continue;
        if (written <= 0)
            return -1;
        cursor += (size_t)written;
        size -= (size_t)written;
    }
    return 0;
}

static int zero_tail(const ambit_collector_u8 *value, size_t start, size_t capacity)
{
    size_t index;

    for (index = start; index < capacity; ++index) {
        if (value[index] != 0U)
            return 0;
    }
    return 1;
}

#if defined(AMBIT_NETWORK_CONNECT_COLLECTOR_V02) \
    || defined(AMBIT_NETWORK_SOCKET_COLLECTOR_V03) \
    || defined(AMBIT_NETWORK_SOCKET_LISTEN_ACCEPT_COLLECTOR_V03) \
    || defined(AMBIT_NETWORK_SOCKET_TRANSFER_COLLECTOR_V03) \
    || defined(AMBIT_NETWORK_SOCKET_SHUTDOWN_COLLECTOR_V03) \
    || defined(AMBIT_NETWORK_SOCKET_CONNECT_STRESS_COLLECTOR_V03) \
    || defined(AMBIT_NETWORK_SOCKET_SCOPE_COLLECTOR_V03)
static int any_nonzero(const ambit_collector_u8 *value, size_t size)
{
    size_t index;

    for (index = 0U; index < size; ++index) {
        if (value[index] != 0U)
            return 1;
    }
    return 0;
}
#endif

#if defined(AMBIT_NETWORK_SOCKET_COLLECTOR_V03) \
    || defined(AMBIT_NETWORK_SOCKET_LISTEN_ACCEPT_COLLECTOR_V03) \
    || defined(AMBIT_NETWORK_SOCKET_TRANSFER_COLLECTOR_V03) \
    || defined(AMBIT_NETWORK_SOCKET_SHUTDOWN_COLLECTOR_V03) \
    || defined(AMBIT_NETWORK_SOCKET_CONNECT_STRESS_COLLECTOR_V03) \
    || defined(AMBIT_NETWORK_SOCKET_SCOPE_COLLECTOR_V03)
static int valid_v03_endpoint(
    ambit_collector_u16 family,
    ambit_collector_u16 kind_and_flags,
    ambit_collector_u16 port,
    ambit_collector_u16 length,
    const ambit_collector_u8 *address,
    ambit_collector_u16 transport,
    int allow_absent,
    int allow_zero_ip_port,
    int allow_unspecified_local_ip)
{
    const ambit_collector_u16 kind = kind_and_flags & 0x7fffU;

    if (family == 0U && kind_and_flags == 0U && port == 0U && length == 0U)
        return allow_absent && zero_tail(address, 0U,
            AMBIT_NETWORK_SOCKET_ADDRESS_BYTES_V03);
    if ((family == 2U || family == 10U)
        && (transport == 6U || transport == 17U) && kind == 1U
        && (kind_and_flags & 0x8000U) == 0U
        && (port != 0U || allow_zero_ip_port)
        && length == (family == 2U ? 4U : 16U)
        /* INADDR_ANY/in6addr_any is a real local binding, including UDP
         * autobind. It is not an identified remote peer. */
        && (allow_unspecified_local_ip || any_nonzero(address, length)))
        return zero_tail(address, length, AMBIT_NETWORK_SOCKET_ADDRESS_BYTES_V03);
    if (family == 16U
        && (transport == 3U || transport == 4U)
        && ((transport == 3U && kind == 5U)
            || (transport == 4U && kind == 6U))
        && (kind_and_flags & 0x8000U) == 0U && port == 0U && length == 10U)
        return zero_tail(address, length, AMBIT_NETWORK_SOCKET_ADDRESS_BYTES_V03);
    if (family != 1U || (transport != 1U && transport != 2U
            && transport != AMBIT_UNIX_SEQPACKET_TRANSPORT_V01) || port != 0U)
        return 0;
    if (kind == 4U && (kind_and_flags & 0x8000U) == 0U && length == 0U)
        return zero_tail(address, 0U, AMBIT_NETWORK_SOCKET_ADDRESS_BYTES_V03);
    if (length == 0U || length > AMBIT_NETWORK_SOCKET_ADDRESS_BYTES_V03)
        return 0;
    if ((kind == 2U && memchr(address, 0, length) != NULL)
        || (kind == 3U && address[0] != 0U)
        || (kind != 2U && kind != 3U))
        return 0;
    return zero_tail(address, length, AMBIT_NETWORK_SOCKET_ADDRESS_BYTES_V03);
}
#endif

static int valid_record(
    const struct AMBIT_COLLECTOR_RECORD *record,
    size_t size
)
{
#if defined(AMBIT_NETWORK_SOCKET_COLLECTOR_V03) \
    || defined(AMBIT_NETWORK_SOCKET_LISTEN_ACCEPT_COLLECTOR_V03) \
    || defined(AMBIT_NETWORK_SOCKET_TRANSFER_COLLECTOR_V03) \
    || defined(AMBIT_NETWORK_SOCKET_SHUTDOWN_COLLECTOR_V03) \
    || defined(AMBIT_NETWORK_SOCKET_CONNECT_STRESS_COLLECTOR_V03) \
    || defined(AMBIT_NETWORK_SOCKET_SCOPE_COLLECTOR_V03)
#if defined(AMBIT_NETWORK_UNIX_PATH_CONTEXT_V01)
    const struct ambit_network_socket_operation_record_v04 *frame = (const void *)record;
    const struct ambit_unix_socket_path_context_v01 *path;

    if (size != sizeof(*frame))
        return 0;
    path = &frame->remote_path;
    if (path->lookup_boot_ns == 0U) {
        if (!zero_tail((const unsigned char *)path, 0U, sizeof(*path)))
            return 0;
    } else if (path->mount_namespace_inode == 0U || path->socket_inode == 0U
        || path->directory_inode == 0U || path->socket_mount_id == 0U
        || path->directory_mount_id == 0U || path->lookup_boot_ns > record->exit_boot_ns
        || (record->transport_protocol != 1U && record->transport_protocol != AMBIT_UNIX_SEQPACKET_TRANSPORT_V01)
        || record->remote_address_family != 1U
        || record->remote_endpoint_kind != AMBIT_NETWORK_SOCKET_ENDPOINT_PATHNAME_V03
        || record->record_type != AMBIT_COLLECTOR_RECORD_TYPE
        || (record->operation == 3U && path->lookup_boot_ns < record->entry_boot_ns)
        || (record->operation != 3U && path->lookup_boot_ns > record->entry_boot_ns)
        || (record->operation != 5U && record->operation != 6U
            && (record->operation != 3U || record->result_errno != 0U))) {
        return 0;
    }
    return record->abi_version == AMBIT_FRAME_ABI
#else
    return size == sizeof(*record)
        && record->abi_version == AMBIT_COLLECTOR_ABI
#endif
        && ((record->record_type == AMBIT_COLLECTOR_RECORD_TYPE && record->operation != 8U)
            || (record->record_type == AMBIT_NETWORK_SOCKET_DISCONNECT_RECORD_V01 && record->operation == 8U)
            || (record->record_type == AMBIT_NETWORK_SOCKET_PEERLESS_FAILURE_RECORD_V01
                && (record->operation == 5U || record->operation == 7U) && record->result_errno != 0U)
            || (record->record_type == AMBIT_NETWORK_SOCKET_LISTENER_SHUTDOWN_RECORD_V01
                && record->operation == 7U && record->result_errno == 0U
                && record->transport_protocol == 6U
                && (record->local_address_family == 2U || record->local_address_family == 10U)
                && record->local_port != 0U))
#if defined(AMBIT_NETWORK_UNIX_PATH_CONTEXT_V01)
        && record->record_size == AMBIT_FRAME_SIZE(record)
#else
        && record->record_size == sizeof(*record)
#endif
        && record->entry_boot_ns != 0U && record->exit_boot_ns != 0U
        && record->entry_boot_ns <= record->exit_boot_ns
        && record->cgroup_id != 0U && record->network_namespace_inode != 0U
        && record->pid != 0U && record->tgid != 0U && record->socket_fd >= 0
        && record->result_errno <= 4095U && record->socket_cookie != 0U
        && ((record->operation != 8U
            && record->record_type != AMBIT_NETWORK_SOCKET_PEERLESS_FAILURE_RECORD_V01
            && record->record_type != AMBIT_NETWORK_SOCKET_LISTENER_SHUTDOWN_RECORD_V01)
            || (record->remote_address_family == 0U
            && record->remote_endpoint_kind == 0U && record->remote_port == 0U
            && record->remote_address_length == 0U
            && zero_tail(record->remote_address, 0U, sizeof(record->remote_address))))
        && (
#if defined(AMBIT_NETWORK_SOCKET_CONNECT_STRESS_COLLECTOR_V03) \
    || defined(AMBIT_NETWORK_SOCKET_SCOPE_COLLECTOR_V03)
            record->operation == 3U
#elif defined(AMBIT_NETWORK_SOCKET_SHUTDOWN_COLLECTOR_V03)
            record->operation == 3U || record->operation == 7U || record->operation == 8U
#else
            record->operation == 1U || record->operation == 2U
            || record->operation == 4U || record->operation == 5U
            || record->operation == 6U
#endif
        )
        && (record->transport_protocol == 6U
            || record->transport_protocol == 17U
            || record->transport_protocol == 1U
            || record->transport_protocol == 2U
            || record->transport_protocol == 3U
            || record->transport_protocol == 4U
            || (record->transport_protocol == AMBIT_UNIX_SEQPACKET_TRANSPORT_V01
                && record->operation != 8U && (record->operation != 6U || record->remote_address_family == 1U)))
        /* connect selects a peer for datagram sockets too. It does not
         * imply a stream handshake or a populated local endpoint. */
        && ((record->operation != 2U
                && record->operation != 4U && record->operation != 7U)
            || record->transport_protocol == 6U
            || record->transport_protocol == 1U
            || record->transport_protocol == AMBIT_UNIX_SEQPACKET_TRANSPORT_V01
            || record->record_type == AMBIT_NETWORK_SOCKET_PEERLESS_FAILURE_RECORD_V01)
        && ((record->operation == 1U || record->operation == 2U)
            ? (valid_v03_endpoint(record->local_address_family,
                    record->local_endpoint_kind, record->local_port,
                    record->local_address_length, record->local_address,
                    record->transport_protocol, 0,
                    record->operation == 1U || record->operation == 2U, 1)
                && valid_v03_endpoint(record->remote_address_family,
                    record->remote_endpoint_kind, record->remote_port,
                    record->remote_address_length, record->remote_address,
                    record->transport_protocol, 1, 0, 0))
            : (valid_v03_endpoint(record->local_address_family,
                    record->local_endpoint_kind, record->local_port,
                    record->local_address_length, record->local_address,
                    record->transport_protocol, 1, 0, 1)
                && valid_v03_endpoint(record->remote_address_family,
                    record->remote_endpoint_kind, record->remote_port,
                    record->remote_address_length, record->remote_address,
                    record->transport_protocol, record->operation == 6U || record->operation == 8U
                        || record->record_type == AMBIT_NETWORK_SOCKET_PEERLESS_FAILURE_RECORD_V01
                        || record->record_type == AMBIT_NETWORK_SOCKET_LISTENER_SHUTDOWN_RECORD_V01,
                    /* UDP connect can select port zero without sending a packet. */
                    (record->result_errno != 0U
                        && (record->operation == 3U || record->operation == 5U))
                        || (record->operation == 3U && record->transport_protocol == 17U), 0)))
        && (((record->operation == 5U || record->operation == 6U)
                && record->result_errno == 0U)
            ? record->has_bytes_transferred == 1U
            : (record->has_bytes_transferred == 0U
                && record->bytes_transferred == 0U))
        && record->comm_length > 0U
        && record->comm_length <= AMBIT_NETWORK_SOCKET_COMM_BYTES_V03
        && zero_tail(record->comm, record->comm_length,
            AMBIT_NETWORK_SOCKET_COMM_BYTES_V03)
        && zero_tail(record->reserved, 0U, sizeof(record->reserved));
#elif defined(AMBIT_NETWORK_CONNECT_COLLECTOR_V02)
    const int ip = record->address_family == 2U || record->address_family == 10U;
    const int unix_socket = record->address_family == 1U;

    return size == sizeof(*record)
        && record->abi_version == AMBIT_COLLECTOR_ABI
        && record->record_type == AMBIT_COLLECTOR_RECORD_TYPE
        && record->record_size == sizeof(*record)
        && record->entry_boot_ns != 0U && record->exit_boot_ns != 0U
        && record->entry_boot_ns <= record->exit_boot_ns
        && record->cgroup_id != 0U && record->network_namespace_inode != 0U
        && record->pid != 0U && record->tgid != 0U && record->socket_fd >= 0
        && record->result_errno <= 4095U && record->socket_cookie != 0U
        && ((ip && record->transport_protocol == 6U
                && record->endpoint_kind == 0U && record->remote_port != 0U
                && record->remote_address_length
                    == (record->address_family == 2U ? 4U : 16U)
                && any_nonzero(record->remote_address,
                    record->remote_address_length))
            || (unix_socket && record->transport_protocol == 1U
                && (record->endpoint_kind == 1U || record->endpoint_kind == 2U)
                && record->remote_port == 0U
                && record->remote_address_length > 0U
                && record->remote_address_length
                    <= AMBIT_NETWORK_CONNECT_QUALIFICATION_ADDRESS_BYTES_V02
                && ((record->endpoint_kind == 1U
                        && record->remote_address[0] == (ambit_collector_u8)'/')
                    || (record->endpoint_kind == 2U
                        && record->remote_address[0] == 0U))))
        && record->comm_length > 0U
        && record->comm_length <= AMBIT_NETWORK_CONNECT_QUALIFICATION_COMM_BYTES_V02
        && zero_tail(record->remote_address, record->remote_address_length,
            AMBIT_NETWORK_CONNECT_QUALIFICATION_ADDRESS_BYTES_V02)
        && zero_tail(record->comm, record->comm_length,
            AMBIT_NETWORK_CONNECT_QUALIFICATION_COMM_BYTES_V02)
        && zero_tail(record->reserved, 0U, sizeof(record->reserved));
#else
    return size == sizeof(*record)
        && record->abi_version == AMBIT_COLLECTOR_ABI
        && record->record_type == AMBIT_COLLECTOR_RECORD_TYPE
        && record->record_size == sizeof(*record)
        && record->entry_boot_ns <= record->exit_boot_ns
        && record->cgroup_id != 0U && record->network_namespace_inode != 0U
        && record->pid != 0U && record->tgid != 0U && record->socket_fd >= 0
        && record->result_errno == 0U && record->socket_cookie != 0U
        && record->address_family == AMBIT_NETWORK_CONNECT_QUALIFICATION_AF_INET_V01
        && record->transport_protocol
            == AMBIT_NETWORK_CONNECT_QUALIFICATION_IPPROTO_TCP_V01
        && record->remote_port != 0U && record->reserved_port == 0U
        && zero_tail(record->remote_address, 4U,
            AMBIT_NETWORK_CONNECT_QUALIFICATION_ADDRESS_BYTES_V01)
        && record->reserved == 0U;
#endif
}

static void report_rejected_record(
    const struct AMBIT_COLLECTOR_RECORD *record,
    size_t size
)
{
#if defined(AMBIT_NETWORK_SOCKET_COLLECTOR_V03) \
    || defined(AMBIT_NETWORK_SOCKET_LISTEN_ACCEPT_COLLECTOR_V03) \
    || defined(AMBIT_NETWORK_SOCKET_TRANSFER_COLLECTOR_V03) \
    || defined(AMBIT_NETWORK_SOCKET_SHUTDOWN_COLLECTOR_V03) \
    || defined(AMBIT_NETWORK_SOCKET_CONNECT_STRESS_COLLECTOR_V03) \
    || defined(AMBIT_NETWORK_SOCKET_SCOPE_COLLECTOR_V03)
    const size_t expected_size =
#if defined(AMBIT_NETWORK_UNIX_PATH_CONTEXT_V01)
        AMBIT_FRAME_SIZE(record);
#else
        sizeof(*record);
#endif
    if (record == NULL || size != expected_size) {
        (void)fprintf(stderr,
            AMBIT_COLLECTOR_NAME ": rejected record size=%zu expected=%zu\\n",
            size, expected_size);
        return;
    }
    (void)fprintf(stderr,
        AMBIT_COLLECTOR_NAME ": rejected record abi=%u type=%u declared_size=%u"
        " operation=%u transport=%u result_errno=%u bytes=%u"
        " local={family=%u,kind=%u,port=%u,length=%u}"
        " remote={family=%u,kind=%u,port=%u,length=%u}\\n",
        (unsigned int)record->abi_version,
        (unsigned int)record->record_type,
        (unsigned int)record->record_size,
        (unsigned int)record->operation,
        (unsigned int)record->transport_protocol,
        (unsigned int)record->result_errno,
        (unsigned int)record->has_bytes_transferred,
        (unsigned int)record->local_address_family,
        (unsigned int)record->local_endpoint_kind,
        (unsigned int)record->local_port,
        (unsigned int)record->local_address_length,
        (unsigned int)record->remote_address_family,
        (unsigned int)record->remote_endpoint_kind,
        (unsigned int)record->remote_port,
        (unsigned int)record->remote_address_length);
    /* Preserve the rejected bytes for diagnosis, never in the accepted raw
     * stream. That keeps validator failure independent from error reporting. */
    {
        const unsigned char *bytes = (const unsigned char *)record;
        size_t index;

        (void)fprintf(stderr, AMBIT_COLLECTOR_NAME ": rejected_record_hex=");
        for (index = 0U; index < expected_size; index++)
            (void)fprintf(stderr, "%02x", (unsigned int)bytes[index]);
        (void)fputc('\n', stderr);
    }
#else
    (void)record;
    (void)fprintf(stderr,
        AMBIT_COLLECTOR_NAME ": rejected record size=%zu expected=%zu\\n",
        size, sizeof(*record));
#endif
}

static int receive_record(void *opaque, void *data, size_t size)
{
    struct output_state *output = opaque;
    const struct AMBIT_COLLECTOR_RECORD *record = data;

    /* libbpf can return an error after invoking earlier callbacks in this
     * poll. Count callbacks, including the record that triggered the error. */
    output->records_received++;
    if (!valid_record(record, size)) {
        output->abi_records_rejected++;
        if (output->abi_records_rejected <= 8U)
            report_rejected_record(record, size);
        /* Count the gap at closure and let libbpf deliver subsequent samples. */
        return 0;
    }
#ifdef AMBIT_DELIVERY_BATCH_V01
    if (ambit_delivery_append(&output->delivery, record, size, ambit_delivery_fd, &output->descriptor) != 0) {
#else
    if (write_all(output->descriptor, record, size) != 0) {
#endif
        output->write_failures++;
        return -1;
    }
    output->records_written++;
    return 0;
}

static int map_fd(struct bpf_object *object, const char *name)
{
    struct bpf_map *map = bpf_object__find_map_by_name(object, name);

    return map == NULL ? -1 : bpf_map__fd(map);
}

/* Entry detachment closes the admitted cohort; it does not end calls already
 * running. Keep their socket/detail/return hooks until they finish or until the
 * observer's bounded drain expires. Never wait for or stop workload processes. */
static int pending_operations(struct bpf_object *object)
{
    static const char *const names[] = {
        "ambit_netop3_lifecycle_pending",
        "ambit_netop3_transfer_connect_pending",
        "ambit_netop3_lifecycle_socketpair_pending",
        "ambit_netop3_bind_pending",
        "ambit_netq2_connect_pending",
        "ambit_netq_connect_pending",
    };
    size_t index;
    int found = 0;

    for (index = 0U; index < sizeof(names) / sizeof(names[0]); ++index) {
        ambit_collector_u32 key;
        const int descriptor = map_fd(object, names[index]);

        if (descriptor < 0)
            continue;
        found = 1;
        if (bpf_map_get_next_key(descriptor, NULL, &key) == 0)
            return 1;
        if (errno != ENOENT)
            return -1;
    }
    return found ? 0 : -1;
}

static int drain_admitted_calls(struct bpf_object *object, struct ring_buffer *ring, struct output_state *output)
{
    struct timespec now;
    ambit_collector_u64 started;

    if (clock_gettime(CLOCK_MONOTONIC, &now) != 0)
        return 81;
    started = (ambit_collector_u64)now.tv_sec * 1000000000ULL
        + (ambit_collector_u64)now.tv_nsec;
    for (;;) {
        const int pending = pending_operations(object);
        int consumed;
        ambit_collector_u64 current;

        if (pending == 0)
            return 0;
        if (pending < 0)
            return 81;
#ifdef AMBIT_DELIVERY_BATCH_V01
        consumed = ring_buffer__poll(ring, ambit_delivery_wait(&output->delivery, 20));
        if (ambit_delivery_tick(&output->delivery, ambit_delivery_fd, &output->descriptor) != 0)
            return 79;
#else
        (void)output;
        consumed = ring_buffer__poll(ring, 20);
#endif
        if (consumed < 0 && consumed != -EINTR)
            return 79;
        if (clock_gettime(CLOCK_MONOTONIC, &now) != 0)
            return 81;
        current = (ambit_collector_u64)now.tv_sec * 1000000000ULL
            + (ambit_collector_u64)now.tv_nsec;
        if (current - started >= 2000000000ULL) {
            /* A result at the deadline still belongs to the admitted cohort. */
            const int remaining = pending_operations(object);

            return remaining == 0 ? 0 : remaining > 0 ? 80 : 81;
        }
    }
}

#if defined(AMBIT_COLLECTOR_ATTACH_ALL)
static int is_admission_section(const char *section)
{
    static const char prefix[] = "tracepoint/syscalls/sys_enter_";

    return section != NULL && strncmp(section, prefix, sizeof(prefix) - 1U) == 0;
}

static int attach_ordered_programs(struct bpf_object *object, struct bpf_link **links,
    unsigned char *admission_links, size_t capacity, size_t *link_count)
{
    struct bpf_program *program;
    size_t admission_count = 0U;
    int phase;

    /* Complete the observation path before admitting any syscall. The reverse
     * shutdown protocol removes admission first and retains this path to drain. */
    for (phase = 0; phase < 2; ++phase) {
        bpf_object__for_each_program(program, object) {
            const int admission = is_admission_section(bpf_program__section_name(program));
            struct bpf_link *link;

            if (admission != phase)
                continue;
            if (*link_count >= capacity)
                return 74;
            link = bpf_program__attach(program);
            if (link == NULL || libbpf_get_error(link) != 0) {
                bpf_link__destroy(link);
                return 74;
            }
            links[*link_count] = link;
            admission_links[*link_count] = (unsigned char)admission;
            ++*link_count;
            if (admission != 0)
                ++admission_count;
        }
    }
    return *link_count != 0U && admission_count != 0U ? 0 : 74;
}
#endif

#if !defined(AMBIT_COLLECTOR_ATTACH_ALL)
static struct bpf_link *attach_tracepoint(
    struct bpf_object *object, const char *program_name, const char *tracepoint
)
{
    struct bpf_program *program = bpf_object__find_program_by_name(object, program_name);

    return program == NULL ? NULL
                           : bpf_program__attach_tracepoint(
                                 program, "syscalls", tracepoint
                             );
}
#endif

static int aggregate_counters(
    int descriptor,
    struct AMBIT_COLLECTOR_COUNTERS *result
)
{
    struct AMBIT_COLLECTOR_COUNTERS *per_cpu;
    const ambit_collector_u32 key = 0U;
    int possible_cpus;
    int index;

    memset(result, 0, sizeof(*result));
    possible_cpus = libbpf_num_possible_cpus();
    if (possible_cpus <= 0)
        return -1;
    per_cpu = calloc((size_t)possible_cpus, sizeof(*per_cpu));
    if (per_cpu == NULL)
        return -1;
    if (bpf_map_lookup_elem(descriptor, &key, per_cpu) != 0) {
        free(per_cpu);
        return -1;
    }
    for (index = 0; index < possible_cpus; ++index) {
        result->entries_observed += per_cpu[index].entries_observed;
        result->exits_observed += per_cpu[index].exits_observed;
        result->ring_events_submitted += per_cpu[index].ring_events_submitted;
        result->ring_reservation_failures += per_cpu[index].ring_reservation_failures;
        result->pending_misses += per_cpu[index].pending_misses;
        result->pending_update_failures += per_cpu[index].pending_update_failures;
#if defined(AMBIT_COLLECTOR_HAS_V03_LOSS_DETAILS)
        result->detail_capture_failures += per_cpu[index].detail_capture_failures;
        result->entry_capture_failures += per_cpu[index].entry_capture_failures;
        result->join_misses += per_cpu[index].join_misses;
        result->peer_resolution_misses += per_cpu[index].peer_resolution_misses;
        result->detail_missing_socket += per_cpu[index].detail_missing_socket;
        result->detail_missing_cookie += per_cpu[index].detail_missing_cookie;
        result->detail_missing_namespace += per_cpu[index].detail_missing_namespace;
        result->detail_unsupported_family += per_cpu[index].detail_unsupported_family;
        result->detail_unsupported_socket_type += per_cpu[index].detail_unsupported_socket_type;
        result->detail_map_update_failures += per_cpu[index].detail_map_update_failures;
        result->peer_connected_state_misses += per_cpu[index].peer_connected_state_misses;
        result->peer_user_read_failures += per_cpu[index].peer_user_read_failures;
        result->peer_endpoint_parse_failures += per_cpu[index].peer_endpoint_parse_failures;
#endif
    }
    free(per_cpu);
    return 0;
}

static int install_signals(void)
{
    struct sigaction action;

    memset(&action, 0, sizeof(action));
    action.sa_handler = request_stop;
    sigemptyset(&action.sa_mask);
    return sigaction(SIGTERM, &action, NULL) == 0
        && sigaction(SIGINT, &action, NULL) == 0 ? 0 : -1;
}

static int clean_result(
    int runtime_status,
    const struct AMBIT_COLLECTOR_COUNTERS *counts,
    const struct output_state *output,
    ambit_collector_u64 received
)
{
    return runtime_status == 0
        && counts->entries_observed == counts->exits_observed
        && counts->exits_observed == counts->ring_events_submitted
        && counts->ring_reservation_failures == 0U && counts->pending_misses == 0U
        && counts->pending_update_failures == 0U
        && received == counts->ring_events_submitted
        && output->records_written == received && output->abi_records_rejected == 0U
        && output->write_failures == 0U;
}

#if defined(AMBIT_COLLECTOR_HAS_V03_UNSUPPORTED_FAMILY_MAP)
static void report_unsupported_types(int descriptor, ambit_collector_u64 total)
{
    struct ambit_unsupported_socket_type_v01 current, next;
    unsigned reported = 0U;

    if (total == 0U)
        return;
    while (descriptor >= 0 && reported < AMBIT_UNSUPPORTED_TYPE_EXAMPLES
            && bpf_map_get_next_key(descriptor, reported ? &current : NULL, &next) == 0) {
        (void)fprintf(stderr, "%s: unsupported-type family=%u type=%u protocol=%u operation=%u "
            "tgid=%u tid=%u cgroup_id=%llu entry_boot_ns=%llu\n",
            AMBIT_COLLECTOR_NAME, (unsigned)next.family, (unsigned)next.socket_type,
            (unsigned)next.protocol, (unsigned)next.operation, (unsigned)next.tgid,
            (unsigned)next.pid, (unsigned long long)next.cgroup_id, (unsigned long long)next.entry_boot_ns);
        current = next;
        reported++;
    }
    (void)fprintf(stderr, "%s: unsupported-type-summary total=%llu reported=%u unreported=%llu\n",
        AMBIT_COLLECTOR_NAME, (unsigned long long)total, reported,
        (unsigned long long)(total >= reported ? total - reported : 0U));
}

static void report_family_counts(int descriptor, const char *label)
{
    ambit_collector_u16 current;
    ambit_collector_u16 next;
    ambit_collector_u64 *per_cpu;
    int have_current = 0;
    int possible_cpus;

    if (descriptor < 0)
        return;
    possible_cpus = libbpf_num_possible_cpus();
    if (possible_cpus <= 0)
        return;
    per_cpu = calloc((size_t)possible_cpus, sizeof(*per_cpu));
    if (per_cpu == NULL)
        return;
    while (bpf_map_get_next_key(descriptor,
            have_current ? &current : NULL, &next) == 0) {
        ambit_collector_u64 total = 0U;
        int index;

        if (bpf_map_lookup_elem(descriptor, &next, per_cpu) == 0) {
            for (index = 0; index < possible_cpus; ++index)
                total += per_cpu[index];
            (void)fprintf(stderr,
                "%s: %s family=%u count=%llu\n",
                AMBIT_COLLECTOR_NAME, label, (unsigned int)next,
                (unsigned long long)total);
        }
        current = next;
        have_current = 1;
    }
    free(per_cpu);
}

static void report_length_counts(int descriptor, const char *label, int peer_context)
{
    ambit_collector_u32 current;
    ambit_collector_u32 next;
    ambit_collector_u64 *per_cpu;
    int have_current = 0;
    int possible_cpus;

    if (descriptor < 0)
        return;
    possible_cpus = libbpf_num_possible_cpus();
    if (possible_cpus <= 0)
        return;
    per_cpu = calloc((size_t)possible_cpus, sizeof(*per_cpu));
    if (per_cpu == NULL)
        return;
    while (bpf_map_get_next_key(descriptor,
            have_current ? &current : NULL, &next) == 0) {
        ambit_collector_u64 total = 0U;
        int index;

        if (bpf_map_lookup_elem(descriptor, &next, per_cpu) == 0) {
            for (index = 0; index < possible_cpus; ++index)
                total += per_cpu[index];
            if (peer_context && (next & (1U << 31U)) != 0U) {
                (void)fprintf(stderr,
                    "%s: shutdown-peer-context family=%u state=%u errno=%u "
                    "destination_port_present=%u peer_absence_verified=%u count=%llu\n",
                    AMBIT_COLLECTOR_NAME, (unsigned int)((next >> 20U) & 0xffU),
                    (unsigned int)((next >> 12U) & 0xffU), (unsigned int)(next & 0xfffU),
                    (unsigned int)((next >> 29U) & 1U), (unsigned int)((next >> 30U) & 1U),
                    (unsigned long long)total);
            } else {
                (void)fprintf(stderr, "%s: %s length=%u count=%llu\n",
                    AMBIT_COLLECTOR_NAME, label, (unsigned int)next,
                    (unsigned long long)total);
            }
        }
        current = next;
        have_current = 1;
    }
    free(per_cpu);
}
#endif

static int write_terminal(
    const char *path,
    int runtime_status,
    const struct AMBIT_COLLECTOR_COUNTERS *counts,
    const struct output_state *output,
    ambit_collector_u64 received,
    int clean
)
{
    int descriptor = open(path, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW, 0600);
    int status;

    if (descriptor < 0)
        return -1;
    status = dprintf(descriptor,
        "{\"abi_records_rejected\":%llu,\"disposition\":\"%s\","
        "\"events_written\":%llu,\"kernel_operations_observed\":%llu,"
        "\"pending_misses\":%llu,\"pending_update_failures\":%llu,"
        "\"ring_events_submitted\":%llu,\"ring_reservation_failures\":%llu,"
        "\"runtime_status\":%d,"
        "\"schema_version\":\"ambit.network-connect-qualification-terminal/v0.1\","
        "\"syscall_entries_observed\":%llu,\"syscall_exits_observed\":%llu,"
        "\"userspace_events_received\":%llu,\"userspace_write_failures\":%llu}\n",
        (unsigned long long)output->abi_records_rejected,
        clean ? "clean" : "detected-incomplete",
        (unsigned long long)output->records_written,
        (unsigned long long)counts->exits_observed,
        (unsigned long long)counts->pending_misses,
        (unsigned long long)counts->pending_update_failures,
        (unsigned long long)counts->ring_events_submitted,
        (unsigned long long)counts->ring_reservation_failures,
        runtime_status,
        (unsigned long long)counts->entries_observed,
        (unsigned long long)counts->exits_observed,
        (unsigned long long)received,
        (unsigned long long)output->write_failures);
    if (status < 0 || fsync(descriptor) != 0 || close(descriptor) != 0)
        return -1;
    return 0;
}

static void usage(FILE *stream)
{
#if defined(AMBIT_NETWORK_SOCKET_SUBTREE_COLLECTOR)
    fprintf(stream,
        "usage: " AMBIT_COLLECTOR_NAME " BPF_OBJECT CGROUP_DIRECTORY "
        "TARGET_CGROUP_ID RAW_OUTPUT TERMINAL_OUTPUT READY_FD [--record-output-fd FD]\n");
#elif defined(AMBIT_NETWORK_SOCKET_SCOPE_COLLECTOR_V03)
    fprintf(stream,
        "usage: " AMBIT_COLLECTOR_NAME " BPF_OBJECT exact|target-and-descendants "
        "TARGET_CGROUP_ID WORKLOAD_CGROUP_ID RAW_OUTPUT TERMINAL_OUTPUT READY_FD [--record-output-fd FD]\n");
#else
    fprintf(stream,
        "usage: " AMBIT_COLLECTOR_NAME " BPF_OBJECT "
        "TARGET_CGROUP_ID RAW_OUTPUT TERMINAL_OUTPUT READY_FD [--record-output-fd FD]\n");
#endif
}

int main(int argc, char **argv)
{
    struct AMBIT_COLLECTOR_CONFIG config = {0};
    struct AMBIT_COLLECTOR_COUNTERS counts = {0};
    struct output_state output = {0};
    struct bpf_object *object = NULL;
#if defined(AMBIT_COLLECTOR_ATTACH_ALL)
    /* The lifecycle/transfer object owns bind, listen, accept, transfer, and
     * message-style transfer hooks.  Keep this bound explicit and above its
     * 20 current programs; exceeding it still fails closed. */
    struct bpf_link *links[64] = {0};
    unsigned char admission_links[64] = {0};
    size_t link_count = 0U;
#else
    struct bpf_link *entry_link = NULL;
    struct bpf_link *fentry_link = NULL;
    struct bpf_link *exit_link = NULL;
    struct bpf_program *fentry_program;
#endif
    struct ring_buffer *ring = NULL;
    const ambit_collector_u32 zero = 0U;
    ambit_collector_u64 target_cgroup_id;
#if defined(AMBIT_NETWORK_SOCKET_SUBTREE_COLLECTOR)
    int cgroup_fd = -1;
    int tree_fd;
    struct stat cgroup_stat;
    struct statfs cgroup_fs;
    const char *raw_path;
    const char *terminal_path;
#endif
#if defined(AMBIT_NETWORK_SOCKET_SCOPE_COLLECTOR_V03)
    ambit_collector_u64 workload_cgroup_id;
    const ambit_collector_u8 admitted = 1U;
    int scope_fd;
    int scope_match;
    const char *raw_path;
    const char *terminal_path;
#endif
    int config_fd;
    int counters_fd;
    int events_fd;
#if defined(AMBIT_COLLECTOR_HAS_V03_UNSUPPORTED_FAMILY_MAP)
    int unsupported_families_fd = -1;
    int unsupported_types_fd = -1;
    int connect_recovery_families_fd = -1;
    int connect_recovery_lengths_fd = -1;
    int peer_read_contexts_fd = -1;
#endif
    int ready_fd;
    int runtime_status = 0;
    int clean;
    int status = 1;
    int record_output_fd;

    if (ambit_record_output_option_v01(&argc, argv, &record_output_fd) != 0)
        return 64;
    if (argc == 2 && strcmp(argv[1], "--help") == 0) {
        usage(stdout);
        return 0;
    }
#if defined(AMBIT_NETWORK_SOCKET_SUBTREE_COLLECTOR)
    if (argc != 7 || !canonical_absolute_path(argv[1])
        || !canonical_absolute_path(argv[2])
        || parse_u64(argv[3], &target_cgroup_id) != 0
        || !canonical_absolute_path(argv[4]) || !canonical_absolute_path(argv[5])
        || strcmp(argv[4], argv[5]) == 0 || parse_fd(argv[6], &ready_fd) != 0
        || ready_fd <= STDERR_FILENO || geteuid() != 0U) {
        usage(stderr);
        return 64;
    }
    raw_path = argv[4];
    terminal_path = argv[5];
#elif defined(AMBIT_NETWORK_SOCKET_SCOPE_COLLECTOR_V03)
    if (argc != 8 || !canonical_absolute_path(argv[1])
        || (strcmp(argv[2], "exact") != 0
            && strcmp(argv[2], "target-and-descendants") != 0)
        || parse_u64(argv[3], &target_cgroup_id) != 0
        || parse_u64(argv[4], &workload_cgroup_id) != 0
        || !canonical_absolute_path(argv[5]) || !canonical_absolute_path(argv[6])
        || strcmp(argv[5], argv[6]) == 0 || parse_fd(argv[7], &ready_fd) != 0
        || ready_fd <= STDERR_FILENO || geteuid() != 0U) {
        usage(stderr);
        return 64;
    }
    scope_match = strcmp(argv[2], "target-and-descendants") == 0 ? 1 : 0;
    raw_path = argv[5];
    terminal_path = argv[6];
#else
    if (argc != 6 || !canonical_absolute_path(argv[1])
        || parse_u64(argv[2], &target_cgroup_id) != 0
        || !canonical_absolute_path(argv[3]) || !canonical_absolute_path(argv[4])
        || strcmp(argv[3], argv[4]) == 0 || parse_fd(argv[5], &ready_fd) != 0
        || ready_fd <= STDERR_FILENO || geteuid() != 0U) {
        usage(stderr);
        return 64;
    }
    const char *raw_path = argv[3];
    const char *terminal_path = argv[4];
#endif
    output.descriptor = record_output_fd != 0
        ? ambit_record_output_pipe_v01(record_output_fd, ready_fd)
        : open(raw_path, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW, 0600);
    if (output.descriptor < 0 || install_signals() != 0) {
        if (output.descriptor >= 0)
            close(output.descriptor);
        return 74;
    }
#if defined(AMBIT_NETWORK_SOCKET_SUBTREE_COLLECTOR)
    cgroup_fd = open(argv[2], O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW);
    if (cgroup_fd < 0 || fstat(cgroup_fd, &cgroup_stat) != 0
        || fstatfs(cgroup_fd, &cgroup_fs) != 0
        || cgroup_fs.f_type != CGROUP2_SUPER_MAGIC
        || (ambit_collector_u64)cgroup_stat.st_ino != target_cgroup_id) {
        runtime_status = 72;
        goto cleanup;
    }
#endif
    object = bpf_object__open_file(argv[1], NULL);
    if (libbpf_get_error(object) != 0) {
        object = NULL;
        runtime_status = 70;
        goto cleanup;
    }
    if (bpf_object__load(object) != 0) {
        runtime_status = 71;
        goto cleanup;
    }
    config_fd = map_fd(object, AMBIT_CONFIG_MAP);
    counters_fd = map_fd(object, AMBIT_COUNTS_MAP);
    events_fd = map_fd(object, AMBIT_EVENTS_MAP);
#if defined(AMBIT_COLLECTOR_HAS_V03_UNSUPPORTED_FAMILY_MAP)
    unsupported_families_fd = map_fd(object,
        "ambit_netop3_lifecycle_unsupported_families");
    unsupported_types_fd = map_fd(object, "ambit_netop3_unsupported_types");
    connect_recovery_families_fd = map_fd(object,
        "ambit_netop3_lifecycle_connect_recovery_families");
    connect_recovery_lengths_fd = map_fd(object,
        "ambit_netop3_lifecycle_connect_recovery_lengths");
    peer_read_contexts_fd = map_fd(object,
        "ambit_netop3_lifecycle_peer_read_contexts");
#endif
    config.abi_version = AMBIT_COLLECTOR_ABI;
    config.target_cgroup_id = target_cgroup_id;
#if defined(AMBIT_NETWORK_SOCKET_SUBTREE_COLLECTOR)
    config.scope_match = 2U;
    tree_fd = map_fd(object, "ambit_net_tree");
    if (tree_fd < 0 || bpf_map_update_elem(tree_fd, &zero, &cgroup_fd, BPF_ANY) != 0) {
        runtime_status = 72;
        goto cleanup;
    }
#endif
#if defined(AMBIT_NETWORK_SOCKET_SCOPE_COLLECTOR_V03)
    config.scope_match = (ambit_collector_u32)scope_match;
    scope_fd = map_fd(object, "ambit_netop3_lifecycle_scope");
#endif
    if (config_fd < 0 || counters_fd < 0 || events_fd < 0
        || bpf_map_update_elem(config_fd, &zero, &config, BPF_ANY) != 0
#if defined(AMBIT_NETWORK_SOCKET_SCOPE_COLLECTOR_V03)
        || scope_fd < 0
        || (scope_match == 1
            && (bpf_map_update_elem(scope_fd, &target_cgroup_id, &admitted, BPF_ANY) != 0
                || bpf_map_update_elem(scope_fd, &workload_cgroup_id, &admitted, BPF_ANY) != 0))
#endif
        ) {
        runtime_status = 72;
        goto cleanup;
    }
    ring = ring_buffer__new(events_fd, receive_record, &output, NULL);
    if (libbpf_get_error(ring) != 0) {
        ring = NULL;
        runtime_status = 73;
        goto cleanup;
    }
#if defined(AMBIT_COLLECTOR_ATTACH_ALL)
    if (attach_ordered_programs(object, links, admission_links,
            sizeof(links) / sizeof(links[0]), &link_count) != 0) {
        runtime_status = 74;
        goto cleanup;
    }
#else
    entry_link = attach_tracepoint(object, AMBIT_ENTRY_PROGRAM, AMBIT_ENTRY_TRACEPOINT);
    if (entry_link == NULL || libbpf_get_error(entry_link) != 0) {
        entry_link = NULL;
        runtime_status = 74;
        goto cleanup;
    }
    fentry_program = bpf_object__find_program_by_name(object, AMBIT_FENTRY_PROGRAM);
    fentry_link = fentry_program == NULL ? NULL : bpf_program__attach(fentry_program);
    if (fentry_link == NULL || libbpf_get_error(fentry_link) != 0) {
        fentry_link = NULL;
        runtime_status = 74;
        goto cleanup;
    }
    exit_link = attach_tracepoint(object, AMBIT_EXIT_PROGRAM, AMBIT_EXIT_TRACEPOINT);
    if (exit_link == NULL || libbpf_get_error(exit_link) != 0) {
        exit_link = NULL;
        runtime_status = 74;
        goto cleanup;
    }
#endif
    if (write_all(ready_fd, "1", 1U) != 0) {
        runtime_status = 75;
        goto cleanup;
    }
    close(ready_fd);
    ready_fd = -1;
#if defined(AMBIT_COLLECTOR_INITIAL_DRAIN_DELAY_NS)
    {
        struct timespec delay = {
            .tv_sec = AMBIT_COLLECTOR_INITIAL_DRAIN_DELAY_NS / 1000000000L,
            .tv_nsec = AMBIT_COLLECTOR_INITIAL_DRAIN_DELAY_NS % 1000000000L,
        };
        while (!stopping && nanosleep(&delay, &delay) != 0 && errno == EINTR) {
        }
    }
#endif
    while (!stopping) {
#ifdef AMBIT_DELIVERY_BATCH_V01
        int consumed = ring_buffer__poll(ring, ambit_delivery_wait(&output.delivery, 100));
        if (ambit_delivery_tick(&output.delivery, ambit_delivery_fd, &output.descriptor) != 0) {
            runtime_status = 76;
            break;
        }
#else
        int consumed = ring_buffer__poll(ring, 100);
#endif

        if (consumed == -EINTR)
            continue;
        if (consumed < 0) {
            runtime_status = 76;
            break;
        }
    }

cleanup:
    if (ready_fd >= 0)
        close(ready_fd);
    /* First stop admitting calls. Return/detail hooks must remain attached while
     * previously admitted calls finish; arbitrary detach order can itself create
     * entry/exit gaps. No workload is stopped, signalled or waited on here. */
#if defined(AMBIT_COLLECTOR_ATTACH_ALL)
    {
        size_t index;

        for (index = 0U; index < link_count; ++index) {
            if (admission_links[index] != 0U && links[index] != NULL) {
                if (bpf_link__destroy(links[index]) != 0 && runtime_status == 0)
                    runtime_status = 78;
                links[index] = NULL;
            }
        }
    }
#else
    if (entry_link != NULL) {
        if (bpf_link__destroy(entry_link) != 0 && runtime_status == 0)
            runtime_status = 78;
        entry_link = NULL;
    }
#endif
    if (object != NULL && ring != NULL) {
        const int drained = drain_admitted_calls(object, ring, &output);

        if (drained != 0) {
            (void)fprintf(stderr, "%s: admitted-call drain failed status=%d\n",
                AMBIT_COLLECTOR_NAME, drained);
            if (runtime_status == 0)
                runtime_status = drained;
        }
    }
    /* Now detach remaining hooks, drain already submitted records, and sample
     * stable counters while object/maps remain alive. A drain timeout stays an
     * incomplete observation boundary; never reset entry/exit or loss counts. */
#if defined(AMBIT_COLLECTOR_ATTACH_ALL)
    while (link_count > 0U) {
        struct bpf_link *link = links[--link_count];

        if (link != NULL && bpf_link__destroy(link) != 0 && runtime_status == 0)
            runtime_status = 78;
    }
#else
    if (fentry_link != NULL && bpf_link__destroy(fentry_link) != 0 && runtime_status == 0)
        runtime_status = 78;
    if (exit_link != NULL && bpf_link__destroy(exit_link) != 0 && runtime_status == 0)
        runtime_status = 78;
#endif
    if (ring != NULL) {
        int consumed;

        do {
            consumed = ring_buffer__consume(ring);
        } while (consumed > 0);
        if (consumed < 0 && runtime_status == 0)
            runtime_status = 79;
    }
    if (object != NULL && map_fd(object, AMBIT_COUNTS_MAP) >= 0
        && aggregate_counters(map_fd(object, AMBIT_COUNTS_MAP), &counts) != 0)
        runtime_status = runtime_status == 0 ? 77 : runtime_status;
#ifdef AMBIT_DELIVERY_BATCH_V01
    if (ambit_delivery_flush(&output.delivery, ambit_delivery_fd, &output.descriptor) < 0)
        output.write_failures = output.write_failures ? output.write_failures : 1U;
    output.records_written = output.delivery.written / sizeof(struct AMBIT_COLLECTOR_RECORD);
    ambit_delivery_report(&output.delivery);
#endif
    if (ambit_record_output_sync_v01(output.descriptor, record_output_fd != 0) != 0
        || close(output.descriptor) != 0)
        output.write_failures++;
    clean = clean_result(runtime_status, &counts, &output, output.records_received);
#if defined(AMBIT_COLLECTOR_HAS_V03_LOSS_DETAILS)
    if (!clean) {
        (void)fprintf(stderr,
            "%s: loss-detail detail_capture_failures=%llu entry_capture_failures=%llu "
            "join_misses=%llu peer_resolution_misses=%llu detail_missing_socket=%llu "
            "detail_missing_cookie=%llu detail_missing_namespace=%llu "
            "detail_unsupported_family=%llu detail_unsupported_socket_type=%llu "
            "detail_map_update_failures=%llu peer_connected_state_misses=%llu "
            "peer_user_read_failures=%llu peer_endpoint_parse_failures=%llu\n",
            AMBIT_COLLECTOR_NAME,
            (unsigned long long)counts.detail_capture_failures,
            (unsigned long long)counts.entry_capture_failures,
            (unsigned long long)counts.join_misses,
            (unsigned long long)counts.peer_resolution_misses,
            (unsigned long long)counts.detail_missing_socket,
            (unsigned long long)counts.detail_missing_cookie,
            (unsigned long long)counts.detail_missing_namespace,
            (unsigned long long)counts.detail_unsupported_family,
            (unsigned long long)counts.detail_unsupported_socket_type,
            (unsigned long long)counts.detail_map_update_failures,
            (unsigned long long)counts.peer_connected_state_misses,
            (unsigned long long)counts.peer_user_read_failures,
            (unsigned long long)counts.peer_endpoint_parse_failures);
#if defined(AMBIT_COLLECTOR_HAS_V03_UNSUPPORTED_FAMILY_MAP)
        report_family_counts(unsupported_families_fd, "unsupported-family");
        report_unsupported_types(unsupported_types_fd, counts.detail_unsupported_socket_type);
        report_family_counts(connect_recovery_families_fd,
            "connect-recovery-family");
        report_length_counts(connect_recovery_lengths_fd,
            "connect-recovery-length", 0);
        report_length_counts(peer_read_contexts_fd, "peer-read-context", 1);
#endif
    }
#endif
    if (write_terminal(terminal_path, runtime_status, &counts, &output, output.records_received, clean) == 0
        && clean)
        status = 0;
    ring_buffer__free(ring);
    bpf_object__close(object);
#if defined(AMBIT_NETWORK_SOCKET_SUBTREE_COLLECTOR)
    if (cgroup_fd >= 0)
        close(cgroup_fd);
#endif
    return status;
}
