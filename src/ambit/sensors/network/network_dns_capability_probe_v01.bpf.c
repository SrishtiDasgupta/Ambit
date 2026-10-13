#include "vmlinux.h"

#include <bpf/bpf_helpers.h>

static __always_inline int inspect_packet_prefix(struct __sk_buff *skb)
{
    __u8 header[12] = {0};

    if (skb->len >= sizeof(header))
        (void)bpf_skb_load_bytes(skb, 0U, header, sizeof(header));
    return 1;
}

SEC("cgroup_skb/egress")
int ambit_probe_cgroup_skb_egress_packet_prefix(struct __sk_buff *skb)
{
    return inspect_packet_prefix(skb);
}

SEC("cgroup_skb/ingress")
int ambit_probe_cgroup_skb_ingress_packet_prefix(struct __sk_buff *skb)
{
    return inspect_packet_prefix(skb);
}

char LICENSE[] SEC("license") = "GPL";
