#define AMBIT_BOUNDARY_BPF 1
#include "vmlinux.h"
#include <bpf/bpf_helpers.h>
#include <bpf/bpf_tracing.h>
#include <bpf/bpf_core_read.h>
#include "message_boundary.h"

char LICENSE[] SEC("license") = "GPL";
struct {
    __uint(type, BPF_MAP_TYPE_ARRAY); __uint(max_entries, 1);
    __type(key, __u32); __type(value, struct ambit_boundary_config);
} ambit_mb_cfg SEC(".maps");
struct {
    __uint(type, BPF_MAP_TYPE_ARRAY); __uint(max_entries, 1);
    __type(key, __u32); __type(value, struct ambit_boundary_counts);
} ambit_mb_stats SEC(".maps");
struct {
    __uint(type, BPF_MAP_TYPE_RINGBUF); __uint(max_entries, 1 << 22);
} ambit_mb_events SEC(".maps");

/* These user-space layouts are restricted to the pinned Slurm build, not CO-RE. */
struct slurm_buffer { __u32 magic, padding; __u64 head; __u32 size, processed; };

static __always_inline int capture(__u64 pointer, __u32 direction)
{
    __u32 zero = 0;
    __u64 id = bpf_get_current_pid_tgid();
    struct ambit_boundary_config *cfg = bpf_map_lookup_elem(&ambit_mb_cfg, &zero);
    struct ambit_boundary_counts *n = bpf_map_lookup_elem(&ambit_mb_stats, &zero);
    if (!cfg || !n || ((__u32)(id >> 32) != cfg->service_pid &&
                       (__u32)bpf_get_current_uid_gid() != cfg->client_uid))
        return 0;
    __u64 seq = __sync_fetch_and_add(&n->observed, 1) + 1;
    struct ambit_boundary_event *e = bpf_ringbuf_reserve(&ambit_mb_events, sizeof(*e), 0);
    if (!e) { __sync_fetch_and_add(&n->lost, 1); return 0; }
    /* Never emit unused bytes from the ring reservation. */
    ambit_boundary_event_clear(e);
    e->sequence = seq; e->pid = id >> 32; e->tid = (__u32)id;
    e->monotonic_ns = bpf_ktime_get_ns();
    e->direction = direction;
    struct task_struct *task = (struct task_struct *)bpf_get_current_task();
    e->thread_start_ns = BPF_CORE_READ(task, start_time);
    e->process_start_ns = BPF_CORE_READ(task, group_leader, start_time);
    if (!e->thread_start_ns || !e->process_start_ns) e->error = 1;
    if (direction == 1) {
        __u64 parts[3] = {};
        if (bpf_probe_read_user(parts, sizeof(parts), (void *)pointer)) e->error = 2;
#pragma unroll
        for (int i = 0; i < 3; i++) {
            struct slurm_buffer b = {};
            if (!parts[i]) {
                if (i != 1) e->error = 3;
                continue;
            }
            if (bpf_probe_read_user(&b, sizeof(b), (void *)parts[i]) ||
                b.processed > b.size || b.processed > AMBIT_FRAME_PART) {
                e->error = 4; continue;
            }
            e->lengths[i] = b.processed;
            if (b.processed && bpf_probe_read_user(e->data[i], b.processed, (void *)b.head))
                e->error = 5;
        }
    } else {
        struct slurm_buffer b = {};
        if (bpf_probe_read_user(&b, sizeof(b), (void *)pointer) ||
            b.processed != 0 || !b.size || b.size > AMBIT_FRAME_MAX) {
            e->error = 6;
        } else {
#pragma unroll
            for (int i = 0; i < 3; i++) {
                /* Keep a full-width check next to the helper call. The volatile
                 * round trip prevents LLVM eliminating it using facts that the
                 * 5.15 verifier loses across 32-bit arithmetic/extensions.
                 */
                volatile __u64 checked_size = ambit_boundary_chunk_length(b.size, i);
                __u64 size = checked_size;
                if (size > AMBIT_FRAME_PART) {
                    e->error = 9;
                    continue;
                }
                e->lengths[i] = size;
                if (size && bpf_probe_read_user(e->data[i], size,
                                               (void *)(b.head + i * AMBIT_FRAME_PART)))
                    e->error = 7;
            }
        }
    }
    if (!(e->lengths[0] + e->lengths[1] + e->lengths[2])) e->error = 8;
    if (e->error) __sync_fetch_and_add(&n->read_failures, 1);
    __sync_fetch_and_add(&n->emitted, 1);
    bpf_ringbuf_submit(e, 0);
    return 0;
}

SEC("uprobe/send")
int boundary_send(struct pt_regs *ctx)
{ return capture(PT_REGS_PARM2(ctx), 1); }

SEC("uprobe/receive")
int boundary_receive(struct pt_regs *ctx)
{ return capture(PT_REGS_PARM3(ctx), 2); }
