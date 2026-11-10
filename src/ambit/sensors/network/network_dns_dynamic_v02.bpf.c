#include "vmlinux.h"

#include <bpf/bpf_core_read.h>
#include <bpf/bpf_endian.h>
#include <bpf/bpf_helpers.h>
#include <bpf/bpf_tracing.h>

#include "network_dns_dynamic_abi_v02.h"

struct call_owner {
    struct ambit_dns2_key key;
    ambit_dns2_u32 hook;
    ambit_dns2_u32 reserved;
};

struct {
    __uint(type, BPF_MAP_TYPE_ARRAY); __uint(max_entries, 1);
    __type(key, ambit_dns2_u32); __type(value, struct ambit_dns2_config);
} dns2_config SEC(".maps");
struct {
    __uint(type, BPF_MAP_TYPE_CGROUP_ARRAY); __uint(max_entries, 1);
    __type(key, ambit_dns2_u32); __type(value, ambit_dns2_u32);
} dns2_scope SEC(".maps");
struct {
    __uint(type, BPF_MAP_TYPE_PERCPU_ARRAY); __uint(max_entries, 1);
    __type(key, ambit_dns2_u32); __type(value, struct ambit_dns2_counters);
} dns2_counts SEC(".maps");
struct {
    __uint(type, BPF_MAP_TYPE_PERCPU_ARRAY); __uint(max_entries, 1);
    __type(key, ambit_dns2_u32); __type(value, struct ambit_dns2_record);
} dns2_scratch SEC(".maps");
struct {
    __uint(type, BPF_MAP_TYPE_HASH); __uint(max_entries, 4096);
    __type(key, struct ambit_dns2_key); __type(value, struct ambit_dns2_record);
} dns2_callers SEC(".maps");
struct {
    __uint(type, BPF_MAP_TYPE_HASH); __uint(max_entries, 4096);
    __type(key, ambit_dns2_u64); __type(value, struct call_owner);
} dns2_calls SEC(".maps");
struct {
    __uint(type, BPF_MAP_TYPE_HASH); __uint(max_entries, 4096);
    __type(key, struct ambit_dns2_key); __type(value, struct ambit_dns2_record);
} dns2_pending SEC(".maps");
struct {
    __uint(type, BPF_MAP_TYPE_HASH); __uint(max_entries, 4096);
    __type(key, struct ambit_dns2_key); __type(value, ambit_dns2_u32);
} dns2_poison SEC(".maps");
struct {
    __uint(type, BPF_MAP_TYPE_RINGBUF); __uint(max_entries, AMBIT_DNS2_RING_BYTES);
} dns2_events SEC(".maps");

static __always_inline struct ambit_dns2_counters *counts(void)
{
    const ambit_dns2_u32 zero = 0;
    return bpf_map_lookup_elem(&dns2_counts, &zero);
}

static __always_inline struct ambit_dns2_config *configuration(void)
{
    const ambit_dns2_u32 zero = 0;
    return bpf_map_lookup_elem(&dns2_config, &zero);
}

static __always_inline int matched(const struct ambit_dns2_config *config)
{
    if (config == 0 || config->abi_version != 2U)
        return 0;
    if (config->scope_match == AMBIT_DNS2_EXACT)
        return bpf_get_current_cgroup_id() == config->target_cgroup_id;
    if (config->scope_match == AMBIT_DNS2_DESCENDANTS)
        return bpf_current_task_under_cgroup(&dns2_scope, 0U) == 1;
    return 0;
}

static __always_inline void clear_record(struct ambit_dns2_record *record)
{
    volatile ambit_dns2_u64 *words = (volatile ambit_dns2_u64 *)(void *)record;
    int index;
#pragma unroll
    for (index = 0; index < (int)(AMBIT_DNS2_RECORD_BYTES / 8U); index++)
        words[index] = 0;
}

static __always_inline void copy_record(struct ambit_dns2_record *to,
    const struct ambit_dns2_record *from)
{
    volatile ambit_dns2_u64 *out = (volatile ambit_dns2_u64 *)(void *)to;
    const volatile ambit_dns2_u64 *in = (const volatile ambit_dns2_u64 *)(const void *)from;
    int index;
#pragma unroll
    for (index = 0; index < (int)(AMBIT_DNS2_RECORD_BYTES / 8U); index++)
        out[index] = in[index];
}

static __always_inline void poison(const struct ambit_dns2_key *key,
    struct ambit_dns2_counters *counter)
{
    const ambit_dns2_u32 one = 1;
    counter->sender_witness_conflicts++;
    if (bpf_map_update_elem(&dns2_poison, key, &one, BPF_ANY) != 0)
        counter->pending_update_failures++;
    (void)bpf_map_delete_elem(&dns2_pending, key);
    (void)bpf_map_delete_elem(&dns2_callers, key);
}

/* Snapshot the kernel iterator's user bytes. Unsupported iterators and a prefix
 * spanning more than four vectors fail closed; they are never stamped as root. */
static __always_inline int query_bytes(struct msghdr *message,
    struct ambit_dns2_record *record)
{
    const struct iovec *vectors = BPF_CORE_READ(message, msg_iter.iov);
    ambit_dns2_u64 remaining = BPF_CORE_READ(message, msg_iter.count);
    ambit_dns2_u64 skip = BPF_CORE_READ(message, msg_iter.iov_offset);
    ambit_dns2_u64 segments = BPF_CORE_READ(message, msg_iter.nr_segs);
    ambit_dns2_u64 copied = 0;
    ambit_dns2_u64 wanted;
    int index;
    if (BPF_CORE_READ(message, msg_iter.iter_type) != 0U || vectors == 0 || remaining < 12U)
        return -1;
    wanted = remaining > AMBIT_DNS2_PAYLOAD_BYTES ? AMBIT_DNS2_PAYLOAD_BYTES : remaining;
    record->query_payload_truncated = remaining > AMBIT_DNS2_PAYLOAD_BYTES;
#pragma unroll
    for (index = 0; index < 4; index++) {
        struct iovec vector = {};
        ambit_dns2_u64 available;
        ambit_dns2_u64 size;
        if (copied >= wanted || (ambit_dns2_u64)index >= segments)
            break;
        if (bpf_probe_read_kernel(&vector, sizeof(vector), vectors + index) != 0 || skip > vector.iov_len)
            return -1;
        available = vector.iov_len - skip;
        size = available > wanted - copied ? wanted - copied : available;
        /* Keep the helper's length and its bounds in 64-bit registers. The
         * barrier prevents LLVM from replacing these checks with narrower
         * comparisons whose upper-bit proof is lost by older verifiers. */
        asm volatile("" : "+r"(size));
        if (size > 0U) {
            /* copied accumulates across unrolled vectors. Preserve its own
             * direct range check too: a relational copied+size proof alone
             * does not bound a map-value pointer on the target verifier. */
            asm volatile("" : "+r"(copied));
            if (copied >= AMBIT_DNS2_PAYLOAD_BYTES || size > AMBIT_DNS2_PAYLOAD_BYTES
                || size > AMBIT_DNS2_PAYLOAD_BYTES - copied
                || bpf_probe_read_user(record->query_payload + copied, size,
                    (const char *)vector.iov_base + skip) != 0)
                return -1;
            copied += size;
        }
        skip = 0;
    }
    if (copied != wanted || (record->query_payload[2] & 0x80U) != 0U)
        return -1;
    record->query_payload_length = (ambit_dns2_u16)copied;
    record->transaction_id = ((ambit_dns2_u16)record->query_payload[0] << 8U) | record->query_payload[1];
    return 0;
}

static __always_inline int server(struct socket *socket, struct msghdr *message,
    struct ambit_dns2_record *record)
{
    void *address = BPF_CORE_READ(message, msg_name);
    ambit_dns2_u16 port;
    record->address_family = socket->sk->__sk_common.skc_family;
    if (record->address_family != 2U && record->address_family != 10U)
        return -1;
    if (address != 0) {
        ambit_dns2_u16 family;
        int size = BPF_CORE_READ(message, msg_namelen);
        if (size < (record->address_family == 2U ? 16 : 28)
            || bpf_probe_read_kernel(&family, sizeof(family), address) != 0
            || family != record->address_family
            || bpf_probe_read_kernel(&port, sizeof(port), (const char *)address + 2) != 0)
            return -1;
        if (bpf_probe_read_kernel(record->server_address, record->address_family == 2U ? 4U : 16U,
                (const char *)address + (record->address_family == 2U ? 4U : 8U)) != 0)
            return -1;
    } else {
        port = socket->sk->__sk_common.skc_dport;
        if (record->address_family == 2U) {
            if (bpf_probe_read_kernel(record->server_address, 4U, &socket->sk->__sk_common.skc_daddr) != 0)
                return -1;
        } else if (bpf_probe_read_kernel(record->server_address, 16U, &socket->sk->__sk_common.skc_v6_daddr) != 0)
            return -1;
    }
    record->server_port = bpf_ntohs(port);
    return 0;
}

static __always_inline int send_enter(struct socket *socket, struct msghdr *message,
    ambit_dns2_u32 hook)
{
    const ambit_dns2_u32 zero = 0;
    struct ambit_dns2_config *config = configuration();
    struct ambit_dns2_counters *counter;
    struct ambit_dns2_record *record;
    struct ambit_dns2_key key = {};
    struct call_owner owner = {};
    struct task_struct *task;
    ambit_dns2_u64 caller, credentials;
    int index;
    if (!matched(config) || socket == 0 || socket->sk == 0 || message == 0)
        return 0;
    caller = bpf_get_current_pid_tgid();
    /* The outer security-checked call and the INET call may be nested. Only
     * the owning hook emits/cleans that call. INET hooks also cover batched
     * paths which bypass sock_sendmsg after their first address check. */
    if (bpf_map_lookup_elem(&dns2_calls, &caller))
        return 0;
    counter = counts();
    record = bpf_map_lookup_elem(&dns2_scratch, &zero);
    if (counter == 0)
        return 0;
    if (record == 0) {
        counter->identity_read_failures++;
        return 0;
    }
    clear_record(record);
    if (socket->sk->__sk_common.skc_family != 2U && socket->sk->__sk_common.skc_family != 10U)
        return 0;
    if (server(socket, message, record) != 0) {
        counter->identity_read_failures++;
        return 0;
    }
    if (record->server_port != config->server_port)
        return 0;
    if (socket->sk->sk_protocol != 17U) {
        counter->unsupported_topology++; /* DNS/TCP is not silently accepted. */
        return 0;
    }
    counter->sender_calls_observed++;
    if (query_bytes(message, record) != 0) {
        counter->unsupported_topology++;
        return 0;
    }
    caller = bpf_get_current_pid_tgid();
    credentials = bpf_get_current_uid_gid();
    task = (struct task_struct *)bpf_get_current_task();
    record->abi_version = 2;
    record->record_type = AMBIT_DNS2_QUERY_RESPONSE;
    record->record_size = sizeof(*record);
    record->query_boot_ns = bpf_ktime_get_boot_ns();
    record->query_cpu = bpf_get_smp_processor_id();
    record->pid = (ambit_dns2_u32)caller;
    record->tgid = (ambit_dns2_u32)(caller >> 32U);
    record->uid = (ambit_dns2_u32)credentials;
    record->gid = (ambit_dns2_u32)(credentials >> 32U);
    record->cgroup_id = bpf_get_current_cgroup_id();
    record->socket_cookie = bpf_get_socket_cookie(socket->sk);
    record->network_namespace_inode = socket->sk->__sk_common.skc_net.net->ns.inum;
    record->task_start_boot_ns = BPF_CORE_READ(task, start_boottime);
    record->process_start_boot_ns = BPF_CORE_READ(task, group_leader, start_boottime);
    (void)bpf_get_current_comm(record->comm, sizeof(record->comm));
#pragma unroll
    for (index = 0; index < 16; index++) {
        if (!record->comm[index])
            break;
        record->comm_length++;
    }
    if (!record->socket_cookie || !record->network_namespace_inode || !record->task_start_boot_ns
        || !record->process_start_boot_ns || !record->comm_length) {
        counter->identity_read_failures++;
        return 0;
    }
    key.socket_cookie = record->socket_cookie;
    key.transaction_id = record->transaction_id;
    if (bpf_map_lookup_elem(&dns2_poison, &key) || bpf_map_lookup_elem(&dns2_pending, &key)
        || bpf_map_lookup_elem(&dns2_callers, &key)) {
        poison(&key, counter);
        return 0;
    }
    if (bpf_map_update_elem(&dns2_callers, &key, record, BPF_NOEXIST) != 0) {
        poison(&key, counter);
        counter->pending_update_failures++;
        return 0;
    }
    owner.key = key;
    owner.hook = hook;
    if (bpf_map_update_elem(&dns2_calls, &caller, &owner, BPF_NOEXIST) != 0) {
        (void)bpf_map_delete_elem(&dns2_callers, &key);
        counter->pending_update_failures++;
        return 0;
    }
    counter->sender_witnesses_created++;
    return 0;
}

static __always_inline int send_exit(int result, ambit_dns2_u32 hook)
{
    const ambit_dns2_u64 caller = bpf_get_current_pid_tgid();
    struct call_owner *saved = bpf_map_lookup_elem(&dns2_calls, &caller);
    struct ambit_dns2_counters *counter = counts();
    struct ambit_dns2_key key;
    struct ambit_dns2_record *record, *output;
    if (saved == 0 || counter == 0 || saved->hook != hook)
        return 0;
    key = saved->key;
    record = bpf_map_lookup_elem(&dns2_callers, &key);
    if (result < 0) {
        counter->sender_calls_failed++;
        if (record != 0 && record->pid == (ambit_dns2_u32)caller
            && !bpf_map_lookup_elem(&dns2_poison, &key)) {
            output = bpf_ringbuf_reserve(&dns2_events, sizeof(*output), 0);
            if (output == 0)
                counter->ring_reservation_failures++;
            else {
                copy_record(output, record);
                output->record_type = AMBIT_DNS2_FAILED_SEND;
                output->result_errno = (ambit_dns2_u16)-result;
                output->response_boot_ns = bpf_ktime_get_boot_ns();
                output->response_cpu = bpf_get_smp_processor_id();
                bpf_ringbuf_submit(output, 0);
                counter->ring_events_submitted++;
            }
        } else
            counter->sender_witness_misses++;
    } else if (record != 0 && record->pid == (ambit_dns2_u32)caller) {
        /* Successful send not seen by packet capture, including unsupported
         * GSO/corking/route topology. Do not claim complete DNS capture. */
        counter->sender_witness_misses++;
    }
    if (record != 0 && record->pid == (ambit_dns2_u32)caller)
        (void)bpf_map_delete_elem(&dns2_callers, &key);
    (void)bpf_map_delete_elem(&dns2_calls, &caller);
    return 0;
}

SEC("fentry/sock_sendmsg")
int BPF_PROG(dns2_send_enter, struct socket *socket, struct msghdr *message)
{
    (void)ctx;
    return send_enter(socket, message, 1);
}
SEC("fexit/sock_sendmsg")
int BPF_PROG(dns2_send_exit, struct socket *socket, struct msghdr *message, int result)
{
    (void)ctx;
    (void)socket; (void)message;
    return send_exit(result, 1);
}
SEC("fentry/inet_sendmsg")
int BPF_PROG(dns2_inet_enter, struct socket *socket, struct msghdr *message, size_t size)
{
    (void)ctx;
    (void)size;
    return send_enter(socket, message, 2);
}
SEC("fexit/inet_sendmsg")
int BPF_PROG(dns2_inet_exit, struct socket *socket, struct msghdr *message, size_t size, int result)
{
    (void)ctx;
    (void)socket; (void)message; (void)size;
    return send_exit(result, 2);
}
SEC("fentry/inet6_sendmsg")
int BPF_PROG(dns2_inet6_enter, struct socket *socket, struct msghdr *message, size_t size)
{
    (void)ctx;
    (void)size;
    return send_enter(socket, message, 3);
}
SEC("fexit/inet6_sendmsg")
int BPF_PROG(dns2_inet6_exit, struct socket *socket, struct msghdr *message, size_t size, int result)
{
    (void)ctx;
    (void)socket; (void)message; (void)size;
    return send_exit(result, 3);
}

struct ambit_dns2_packet {
    ambit_dns2_u32 offset, length;
    ambit_dns2_u16 family, source_port, destination_port, transaction;
    ambit_dns2_u8 source[16], destination[16];
};

static __always_inline int packet(struct __sk_buff *skb, struct ambit_dns2_packet *parsed,
    const struct ambit_dns2_config *config, struct ambit_dns2_counters *counter, int response)
{
    ambit_dns2_u8 first, protocol;
    ambit_dns2_u16 ports[2], fragment, udp_length, transaction;
    ambit_dns2_u32 ip_bytes;
    if (bpf_skb_load_bytes(skb, 0, &first, 1) != 0)
        return -1;
    if ((first >> 4U) == 4U) {
        ip_bytes = (first & 15U) * 4U;
        if (ip_bytes < 20U || ip_bytes > 60U || bpf_skb_load_bytes(skb, 9, &protocol, 1) != 0)
            return -1;
        if (protocol != 17U && protocol != 6U)
            return -1;
        if (bpf_skb_load_bytes(skb, 6, &fragment, 2) != 0 || (bpf_ntohs(fragment) & 0x3fffU)) {
            counter->unsupported_topology++;
            return -1;
        }
        parsed->family = 2;
        if (bpf_skb_load_bytes(skb, 12, parsed->source, 4) != 0
            || bpf_skb_load_bytes(skb, 16, parsed->destination, 4) != 0)
            return -1;
    } else if ((first >> 4U) == 6U) {
        ip_bytes = 40;
        if (bpf_skb_load_bytes(skb, 6, &protocol, 1) != 0)
            return -1;
        if (protocol != 17U && protocol != 6U) {
            if (protocol == 0U || protocol == 43U || protocol == 44U || protocol == 50U || protocol == 51U || protocol == 60U)
                counter->unsupported_topology++;
            return -1;
        }
        parsed->family = 10;
        if (bpf_skb_load_bytes(skb, 8, parsed->source, 16) != 0
            || bpf_skb_load_bytes(skb, 24, parsed->destination, 16) != 0)
            return -1;
    } else
        return -1;
    if (bpf_skb_load_bytes(skb, ip_bytes, ports, sizeof(ports)) != 0)
        return -1;
    parsed->source_port = bpf_ntohs(ports[0]);
    parsed->destination_port = bpf_ntohs(ports[1]);
    if ((response ? parsed->source_port : parsed->destination_port) != config->server_port)
        return -1;
    if (protocol != 17U) {
        counter->unsupported_topology++;
        return -1;
    }
    if (bpf_skb_load_bytes(skb, ip_bytes + 4U, &udp_length, 2) != 0)
        return -1;
    parsed->length = bpf_ntohs(udp_length);
    parsed->offset = ip_bytes + 8U;
    if (parsed->length < 20U || ip_bytes + parsed->length > skb->len) {
        counter->unsupported_topology++;
        return -1;
    }
    parsed->length -= 8U;
    if (bpf_skb_load_bytes(skb, parsed->offset, &transaction, 2) != 0)
        return -1;
    parsed->transaction = bpf_ntohs(transaction);
    return 0;
}

SEC("cgroup_skb/egress")
int dns2_query(struct __sk_buff *skb)
{
    const ambit_dns2_u32 zero = 0;
    struct ambit_dns2_config *config = configuration();
    struct ambit_dns2_counters *counter = counts();
    struct ambit_dns2_record *witness, *record, *output;
    struct ambit_dns2_key key = {};
    struct ambit_dns2_packet parsed = {};
    ambit_dns2_u64 length;
    int index;
    if (config == 0 || counter == 0 || packet(skb, &parsed, config, counter, 0) != 0)
        return 1;
    counter->queries_observed++;
    key.socket_cookie = bpf_get_socket_cookie(skb);
    key.transaction_id = parsed.transaction;
    witness = bpf_map_lookup_elem(&dns2_callers, &key);
    record = bpf_map_lookup_elem(&dns2_scratch, &zero);
    if (!key.socket_cookie || witness == 0 || record == 0 || bpf_map_lookup_elem(&dns2_poison, &key)) {
        counter->sender_witness_misses++;
        return 1;
    }
    if (bpf_map_lookup_elem(&dns2_pending, &key)) {
        poison(&key, counter);
        return 1;
    }
    copy_record(record, witness);
    length = parsed.length > AMBIT_DNS2_PAYLOAD_BYTES ? AMBIT_DNS2_PAYLOAD_BYTES : parsed.length;
    /* Retain the direct helper-size proof after LLVM's packet/map comparisons. */
    asm volatile("" : "+r"(length));
    if (length < 12U || length > AMBIT_DNS2_PAYLOAD_BYTES
        || length != witness->query_payload_length || parsed.family != witness->address_family
        || parsed.destination_port != witness->server_port
        || bpf_skb_load_bytes(skb, parsed.offset, record->query_payload, length) != 0)
        goto mismatch;
#pragma unroll
    for (index = 0; index < 16; index++)
        if (witness->server_address[index] != parsed.destination[index])
            goto mismatch;
#pragma unroll
    for (index = 0; index < (int)AMBIT_DNS2_PAYLOAD_BYTES; index++)
        if ((ambit_dns2_u32)index < length && witness->query_payload[index] != record->query_payload[index])
            goto mismatch;
    record->query_boot_ns = bpf_ktime_get_boot_ns();
    record->query_cpu = bpf_get_smp_processor_id();
    record->local_port = parsed.source_port;
    record->query_payload_truncated |= parsed.length > length;
    if (record->query_payload_truncated)
        counter->unsupported_topology++;
    __builtin_memcpy(record->local_address, parsed.source, 16);
    /* Retain the observed query before any response exists. An unanswered query
     * or a later collision must not erase its observed caller and name bytes. */
    output = bpf_ringbuf_reserve(&dns2_events, sizeof(*output), 0);
    if (output == 0)
        counter->ring_reservation_failures++;
    else {
        copy_record(output, record);
        output->record_type = AMBIT_DNS2_WIRE_QUERY;
        output->response_boot_ns = output->query_boot_ns;
        bpf_ringbuf_submit(output, 0);
        counter->ring_events_submitted++;
    }
    if (bpf_map_update_elem(&dns2_pending, &key, record, BPF_NOEXIST) != 0)
        poison(&key, counter);
    (void)bpf_map_delete_elem(&dns2_callers, &key);
    return 1;
mismatch:
    counter->sender_payload_mismatches++;
    poison(&key, counter);
    return 1;
}

SEC("cgroup_skb/ingress")
int dns2_response(struct __sk_buff *skb)
{
    struct ambit_dns2_config *config = configuration();
    struct ambit_dns2_counters *counter = counts();
    struct ambit_dns2_key key = {};
    struct ambit_dns2_record *pending, *output;
    struct ambit_dns2_packet parsed = {};
    ambit_dns2_u64 length;
    int index;
    if (config == 0 || counter == 0 || packet(skb, &parsed, config, counter, 1) != 0)
        return 1;
    counter->responses_observed++;
    key.socket_cookie = bpf_get_socket_cookie(skb);
    key.transaction_id = parsed.transaction;
    pending = bpf_map_lookup_elem(&dns2_pending, &key);
    if (!key.socket_cookie || pending == 0 || bpf_map_lookup_elem(&dns2_poison, &key))
        goto missing;
    if (pending->address_family != parsed.family || pending->local_port != parsed.destination_port
        || pending->server_port != parsed.source_port)
        goto missing;
#pragma unroll
    for (index = 0; index < 16; index++)
        if (pending->local_address[index] != parsed.destination[index]
            || pending->server_address[index] != parsed.source[index])
            goto missing;
    output = bpf_ringbuf_reserve(&dns2_events, sizeof(*output), 0);
    if (output == 0) {
        counter->ring_reservation_failures++;
        (void)bpf_map_delete_elem(&dns2_pending, &key);
        return 1;
    }
    copy_record(output, pending);
    output->response_boot_ns = bpf_ktime_get_boot_ns();
    output->response_cpu = bpf_get_smp_processor_id();
    length = parsed.length > AMBIT_DNS2_PAYLOAD_BYTES ? AMBIT_DNS2_PAYLOAD_BYTES : parsed.length;
    asm volatile("" : "+r"(length));
    if (length < 12U || length > AMBIT_DNS2_PAYLOAD_BYTES
        || bpf_skb_load_bytes(skb, parsed.offset, output->response_payload, length) != 0) {
        bpf_ringbuf_discard(output, 0);
        counter->pending_update_failures++;
        (void)bpf_map_delete_elem(&dns2_pending, &key);
        return 1;
    }
    output->response_payload_length = (ambit_dns2_u16)length;
    output->response_payload_truncated = parsed.length > length;
    if (output->response_payload_truncated)
        counter->unsupported_topology++;
    bpf_ringbuf_submit(output, 0);
    counter->ring_events_submitted++;
    (void)bpf_map_delete_elem(&dns2_pending, &key);
    return 1;
missing:
    counter->pending_misses++;
    return 1;
}

char LICENSE[] SEC("license") = "GPL";
