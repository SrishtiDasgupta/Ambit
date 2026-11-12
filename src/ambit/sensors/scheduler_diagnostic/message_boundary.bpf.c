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

/* Addresses are only internal lookup keys within captured object lifetimes.
 * Exported connection IDs come from unique creation-call sequence IDs.
 */
struct ambit_mb_connection_key { __u64 process_start, pointer; __u32 pid, pad; };
struct ambit_mb_call_key { __u64 pid_tid, thread_start; __u32 operation, pad; };
struct ambit_mb_call_state { struct ambit_mb_connection_key connection; __u64 call_id, connection_id; };
struct {
    __uint(type, BPF_MAP_TYPE_HASH); __uint(max_entries, 4096);
    __type(key, struct ambit_mb_connection_key); __type(value, __u64);
} ambit_mb_conns SEC(".maps");
struct {
    __uint(type, BPF_MAP_TYPE_HASH); __uint(max_entries, 4096);
    __type(key, struct ambit_mb_call_key); __type(value, struct ambit_mb_call_state);
} ambit_mb_calls SEC(".maps");

/* These user-space layouts are restricted to the pinned Slurm build, not CO-RE. */
struct slurm_buffer { __u32 magic, padding; __u64 head; __u32 size, processed; };

static __always_inline struct ambit_boundary_counts *scope_counts(void)
{
    __u32 zero = 0;
    __u64 id = bpf_get_current_pid_tgid();
    struct ambit_boundary_config *cfg = bpf_map_lookup_elem(&ambit_mb_cfg, &zero);
    struct ambit_boundary_counts *n = bpf_map_lookup_elem(&ambit_mb_stats, &zero);
    if (!cfg || !cfg->service_pid || !n || ((__u32)(id >> 32) != cfg->service_pid &&
                       (__u32)bpf_get_current_uid_gid() != cfg->client_uid))
        return NULL;
    return n;
}

static __always_inline struct ambit_boundary_event *new_event(struct ambit_boundary_counts *n)
{
    __u64 id = bpf_get_current_pid_tgid();
    __u64 seq = __sync_fetch_and_add(&n->observed, 1) + 1;
    struct ambit_boundary_event *e = bpf_ringbuf_reserve(&ambit_mb_events, sizeof(*e), 0);
    if (!e) { __sync_fetch_and_add(&n->lost, 1); return NULL; }
    /* Never emit unused bytes from the ring reservation. */
    ambit_boundary_event_clear(e);
    e->sequence = seq; e->pid = id >> 32; e->tid = (__u32)id;
    e->monotonic_ns = bpf_ktime_get_ns();
    struct task_struct *task = (struct task_struct *)bpf_get_current_task();
    e->thread_start_ns = BPF_CORE_READ(task, start_time);
    e->process_start_ns = BPF_CORE_READ(task, group_leader, start_time);
    if (!e->thread_start_ns || !e->process_start_ns) e->error = 1;
    return e;
}

static __always_inline int publish(struct ambit_boundary_event *e, struct ambit_boundary_counts *n)
{
    if (e->error) __sync_fetch_and_add(&n->read_failures, 1);
    __sync_fetch_and_add(&n->emitted, 1);
    bpf_ringbuf_submit(e, 0);
    return 0;
}

static __always_inline void event_call_key(struct ambit_mb_call_key *key,
                                           const struct ambit_boundary_event *e, __u32 operation)
{
    key->pid_tid = ((__u64)e->pid << 32) | e->tid;
    key->thread_start = e->thread_start_ns;
    key->operation = operation;
}

static __always_inline int track_call(__u64 pointer, __u32 operation, __u32 phase, __s64 result)
{
    struct ambit_boundary_counts *n = scope_counts();
    if (!n) return 0;
    __u32 zero = 0;
    struct ambit_boundary_config *cfg = bpf_map_lookup_elem(&ambit_mb_cfg, &zero);
    /* The daemon's conmgr receive path does not share the client synchronous
     * connection lifetime. Keep its frames, but do not manufacture such a join.
     */
    if (!cfg || (__u32)(bpf_get_current_pid_tgid() >> 32) == cfg->service_pid) return 0;
    struct ambit_boundary_event *e = new_event(n);
    if (!e) return 0;
    e->kind = 2; e->operation = operation; e->phase = phase;
    struct ambit_mb_call_key key = {};
    event_call_key(&key, e, operation);
    if (phase == 1) {
        struct ambit_mb_call_state state = {};
        state.call_id = e->sequence;
        state.connection.pid = e->pid;
        state.connection.process_start = e->process_start_ns;
        state.connection.pointer = pointer;
        if (operation != AMBIT_MB_CREATE) {
            __u64 *cid = bpf_map_lookup_elem(&ambit_mb_conns, &state.connection);
            if (cid) state.connection_id = *cid;
        }
        e->call_id = state.call_id; e->connection_id = state.connection_id;
        if (bpf_map_update_elem(&ambit_mb_calls, &key, &state, BPF_NOEXIST)) e->error = 10;
        else __sync_fetch_and_add(&n->pending_calls, 1);
    } else {
        struct ambit_mb_call_state *stored = bpf_map_lookup_elem(&ambit_mb_calls, &key);
        if (!stored) e->error = 11;
        else {
            struct ambit_mb_call_state state = *stored;
            e->call_id = state.call_id; e->connection_id = state.connection_id;
            e->result = result;
            if (operation == AMBIT_MB_CREATE) {
                e->result = pointer ? 0 : -1;
                if (pointer) {
                    state.connection.pointer = pointer;
                    e->connection_id = state.call_id;
                    if (bpf_map_update_elem(&ambit_mb_conns, &state.connection, &state.call_id, BPF_NOEXIST))
                        e->error = 12;
                    else __sync_fetch_and_add(&n->active_connections, 1);
                }
            } else if (operation == AMBIT_MB_DESTROY && state.connection_id) {
                __u64 *cid = bpf_map_lookup_elem(&ambit_mb_conns, &state.connection);
                if (!cid || *cid != state.connection_id || bpf_map_delete_elem(&ambit_mb_conns, &state.connection))
                    e->error = 13;
                else __sync_fetch_and_sub(&n->active_connections, 1);
            }
            if (bpf_map_delete_elem(&ambit_mb_calls, &key)) e->error = 14;
            else __sync_fetch_and_sub(&n->pending_calls, 1);
        }
    }
    if (e->error) __sync_fetch_and_add(&n->tracking_failures, 1);
    return publish(e, n);
}

static __always_inline int capture(__u64 pointer, __u32 direction)
{
    struct ambit_boundary_counts *n = scope_counts();
    if (!n) return 0;
    struct ambit_boundary_event *e = new_event(n);
    if (!e) return 0;
    e->kind = 1; e->direction = direction;
    struct ambit_mb_call_key key = {};
    event_call_key(&key, e, direction == 1 ? AMBIT_MB_SEND : AMBIT_MB_RECEIVE);
    struct ambit_mb_call_state *call = bpf_map_lookup_elem(&ambit_mb_calls, &key);
    if (call) { e->call_id = call->call_id; e->connection_id = call->connection_id; }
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
    return publish(e, n);
}

SEC("uprobe/send")
int boundary_send(struct pt_regs *ctx)
{ return capture(PT_REGS_PARM2(ctx), 1); }

SEC("uprobe/receive")
int boundary_receive(struct pt_regs *ctx)
{ return capture(PT_REGS_PARM3(ctx), 2); }

SEC("uprobe/create")
int boundary_create_begin(struct pt_regs *ctx)
{ (void)ctx; return track_call(0, AMBIT_MB_CREATE, 1, 0); }
SEC("uretprobe/create")
int boundary_create_end(struct pt_regs *ctx)
{ return track_call(PT_REGS_RC(ctx), AMBIT_MB_CREATE, 2, 0); }
SEC("uprobe/destroy")
int boundary_destroy_begin(struct pt_regs *ctx)
{ return track_call(PT_REGS_PARM1(ctx), AMBIT_MB_DESTROY, 1, 0); }
SEC("uretprobe/destroy")
int boundary_destroy_end(struct pt_regs *ctx)
{ (void)ctx; return track_call(0, AMBIT_MB_DESTROY, 2, 0); }
SEC("uprobe/send_call")
int boundary_send_begin(struct pt_regs *ctx)
{ return track_call(PT_REGS_PARM1(ctx), AMBIT_MB_SEND, 1, 0); }
SEC("uretprobe/send_call")
int boundary_send_end(struct pt_regs *ctx)
{ return track_call(0, AMBIT_MB_SEND, 2, (__s32)PT_REGS_RC(ctx)); }
SEC("uprobe/receive_call")
int boundary_receive_begin(struct pt_regs *ctx)
{ return track_call(PT_REGS_PARM1(ctx), AMBIT_MB_RECEIVE, 1, 0); }
SEC("uretprobe/receive_call")
int boundary_receive_end(struct pt_regs *ctx)
{ return track_call(0, AMBIT_MB_RECEIVE, 2, (__s32)PT_REGS_RC(ctx)); }
