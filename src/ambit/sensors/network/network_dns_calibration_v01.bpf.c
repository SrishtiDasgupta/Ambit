#include "vmlinux.h"

#include <bpf/bpf_endian.h>
#include <bpf/bpf_helpers.h>

#include "network_dns_calibration_abi_v01.h"

struct {
    __uint(type, BPF_MAP_TYPE_ARRAY);
    __uint(max_entries, 1);
    __type(key, ambit_dns_u32);
    __type(value, struct ambit_network_dns_config_v01);
} ambit_dns_config_v01 SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_PERCPU_ARRAY);
    __uint(max_entries, 1);
    __type(key, ambit_dns_u32);
    __type(value, struct ambit_network_dns_counters_v01);
} ambit_dns_counters_v01 SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_PERCPU_ARRAY);
    __uint(max_entries, 1);
    __type(key, ambit_dns_u32);
    __type(value, struct ambit_network_dns_record_v01);
} ambit_dns_scratch_v01 SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_HASH);
    __uint(max_entries, 64);
    __type(key, ambit_dns_u32);
    __type(value, struct ambit_network_dns_record_v01);
} ambit_dns_pending_v01 SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_RINGBUF);
    __uint(max_entries, 256 * 1024);
} ambit_dns_events_v01 SEC(".maps");

struct packet_v01 {
    ambit_dns_u32 dns_offset;
    ambit_dns_u32 dns_length;
    ambit_dns_u16 source_port;
    ambit_dns_u16 destination_port;
    ambit_dns_u16 transaction_id;
};

#define AMBIT_NETWORK_DNS_RECORD_WORDS_V01 \
    ((int)(AMBIT_NETWORK_DNS_RECORD_BYTES_V01 / sizeof(ambit_dns_u64)))

static __always_inline void zero_record_v01(
    struct ambit_network_dns_record_v01 *record)
{
    volatile ambit_dns_u64 *words = (volatile ambit_dns_u64 *)(void *)record;
    int index;

#pragma unroll
    for (index = 0; index < AMBIT_NETWORK_DNS_RECORD_WORDS_V01; index++)
        words[index] = 0U;
}

static __always_inline void copy_record_v01(
    struct ambit_network_dns_record_v01 *destination,
    const struct ambit_network_dns_record_v01 *source)
{
    volatile ambit_dns_u64 *output =
        (volatile ambit_dns_u64 *)(void *)destination;
    const volatile ambit_dns_u64 *input =
        (const volatile ambit_dns_u64 *)(const void *)source;
    int index;

#pragma unroll
    for (index = 0; index < AMBIT_NETWORK_DNS_RECORD_WORDS_V01; index++)
        output[index] = input[index];
}

static __always_inline struct ambit_network_dns_counters_v01 *counts(void)
{
    const ambit_dns_u32 zero = 0U;
    return bpf_map_lookup_elem(&ambit_dns_counters_v01, &zero);
}

static __always_inline int packet(struct __sk_buff *skb, struct packet_v01 *result)
{
    ambit_dns_u8 first;
    ambit_dns_u8 protocol;
    ambit_dns_u16 fragment;
    ambit_dns_u16 ports[2];
    ambit_dns_u16 transaction;
    ambit_dns_u32 ip_bytes;

    if (bpf_skb_load_bytes(skb, 0U, &first, sizeof(first)) != 0
        || (first >> 4U) != 4U)
        return -1;
    ip_bytes = (ambit_dns_u32)(first & 0x0fU) * 4U;
    if (ip_bytes < 20U || ip_bytes > 60U
        || bpf_skb_load_bytes(skb, 9U, &protocol, sizeof(protocol)) != 0
        || protocol != 17U
        || bpf_skb_load_bytes(skb, 6U, &fragment, sizeof(fragment)) != 0
        || (bpf_ntohs(fragment) & 0x3fffU) != 0U
        || bpf_skb_load_bytes(skb, ip_bytes, ports, sizeof(ports)) != 0)
        return -1;
    result->dns_offset = ip_bytes + 8U;
    if (skb->len < result->dns_offset + 12U)
        return -1;
    result->dns_length = skb->len - result->dns_offset;
    result->source_port = bpf_ntohs(ports[0]);
    result->destination_port = bpf_ntohs(ports[1]);
    if (bpf_skb_load_bytes(skb, result->dns_offset, &transaction,
            sizeof(transaction)) != 0)
        return -1;
    result->transaction_id = bpf_ntohs(transaction);
    return 0;
}

static __always_inline int capture_payload(
    struct __sk_buff *skb,
    ambit_dns_u32 offset,
    ambit_dns_u32 length,
    ambit_dns_u8 *destination,
    ambit_dns_u16 *captured,
    ambit_dns_u16 *truncated)
{
    ambit_dns_u32 bounded = length;

    if (bounded > AMBIT_NETWORK_DNS_PAYLOAD_BYTES_V01)
        bounded = AMBIT_NETWORK_DNS_PAYLOAD_BYTES_V01;
    if (bounded < 12U
        || bpf_skb_load_bytes(skb, offset, destination, bounded) != 0)
        return -1;
    *captured = (ambit_dns_u16)bounded;
    *truncated = length > bounded ? 1U : 0U;
    return 0;
}

SEC("cgroup_skb/egress")
int ambit_dns_query_egress_v01(struct __sk_buff *skb)
{
    const ambit_dns_u32 zero = 0U;
    const ambit_dns_u64 pid_tgid = bpf_get_current_pid_tgid();
    const ambit_dns_u64 uid_gid = bpf_get_current_uid_gid();
    const ambit_dns_u64 cgroup_id = bpf_get_current_cgroup_id();
    struct ambit_network_dns_counters_v01 *counter;
    struct ambit_network_dns_config_v01 *config;
    struct ambit_network_dns_record_v01 *record;
    struct packet_v01 parsed = {};
    ambit_dns_u32 key;
    int index;

    config = bpf_map_lookup_elem(&ambit_dns_config_v01, &zero);
    if (config == 0 || config->abi_version != AMBIT_NETWORK_DNS_ABI_V01
        || cgroup_id != config->target_cgroup_id
        || (ambit_dns_u32)(pid_tgid >> 32U) != config->expected_tgid
        || packet(skb, &parsed) != 0
        || parsed.destination_port != config->server_port)
        return 1;
    counter = counts();
    if (counter == 0)
        return 1;
    counter->queries_observed++;
    record = bpf_map_lookup_elem(&ambit_dns_scratch_v01, &zero);
    if (record == 0) {
        counter->pending_update_failures++;
        return 1;
    }
    zero_record_v01(record);
    record->abi_version = AMBIT_NETWORK_DNS_ABI_V01;
    record->record_type = AMBIT_NETWORK_DNS_RECORD_V01;
    record->record_size = sizeof(*record);
    record->query_boot_ns = bpf_ktime_get_boot_ns();
    record->cgroup_id = cgroup_id;
    record->network_namespace_inode = config->network_namespace_inode;
    record->query_cpu = bpf_get_smp_processor_id();
    record->pid = (ambit_dns_u32)pid_tgid;
    record->tgid = (ambit_dns_u32)(pid_tgid >> 32U);
    record->uid = (ambit_dns_u32)uid_gid;
    record->gid = (ambit_dns_u32)(uid_gid >> 32U);
    (void)bpf_get_current_comm(record->comm, sizeof(record->comm));
#pragma unroll
    for (index = 0; index < AMBIT_NETWORK_DNS_COMM_BYTES_V01; index++) {
        if (record->comm[index] == 0U)
            break;
        record->comm_length++;
    }
    if (record->comm_length == 0U
        || capture_payload(skb, parsed.dns_offset, parsed.dns_length,
            record->query_payload, &record->query_payload_length,
            &record->query_payload_truncated) != 0) {
        counter->pending_update_failures++;
        return 1;
    }
    key = parsed.transaction_id;
    if (bpf_map_update_elem(&ambit_dns_pending_v01, &key, record,
            BPF_NOEXIST) != 0)
        counter->pending_update_failures++;
    return 1;
}

SEC("cgroup_skb/ingress")
int ambit_dns_response_ingress_v01(struct __sk_buff *skb)
{
    const ambit_dns_u32 zero = 0U;
    struct ambit_network_dns_counters_v01 *counter;
    struct ambit_network_dns_config_v01 *config;
    struct ambit_network_dns_record_v01 *pending;
    struct ambit_network_dns_record_v01 *output;
    struct packet_v01 parsed = {};
    ambit_dns_u32 key;

    config = bpf_map_lookup_elem(&ambit_dns_config_v01, &zero);
    if (config == 0 || config->abi_version != AMBIT_NETWORK_DNS_ABI_V01
        || packet(skb, &parsed) != 0
        || parsed.source_port != config->server_port)
        return 1;
    counter = counts();
    if (counter == 0)
        return 1;
    counter->responses_observed++;
    key = parsed.transaction_id;
    pending = bpf_map_lookup_elem(&ambit_dns_pending_v01, &key);
    if (pending == 0) {
        counter->pending_misses++;
        return 1;
    }
    output = bpf_ringbuf_reserve(&ambit_dns_events_v01, sizeof(*output), 0U);
    if (output == 0) {
        counter->ring_reservation_failures++;
        bpf_map_delete_elem(&ambit_dns_pending_v01, &key);
        return 1;
    }
    copy_record_v01(output, pending);
    output->response_boot_ns = bpf_ktime_get_boot_ns();
    output->response_cpu = bpf_get_smp_processor_id();
    if (capture_payload(skb, parsed.dns_offset, parsed.dns_length,
            output->response_payload, &output->response_payload_length,
            &output->response_payload_truncated) != 0) {
        bpf_ringbuf_discard(output, 0U);
        counter->pending_update_failures++;
        bpf_map_delete_elem(&ambit_dns_pending_v01, &key);
        return 1;
    }
    bpf_ringbuf_submit(output, 0U);
    counter->ring_events_submitted++;
    bpf_map_delete_elem(&ambit_dns_pending_v01, &key);
    return 1;
}

char LICENSE[] SEC("license") = "GPL";
