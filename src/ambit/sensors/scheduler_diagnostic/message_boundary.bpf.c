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
struct ambit_mb_call_state {
    struct ambit_mb_connection_key connection;
    __u64 call_id, connection_id, request_id;
    __u32 response_type, code_valid, return_code, pad;
    __u32 submission_valid, submitted_job_id, submitted_step_id, submission_error;
};
struct {
    __uint(type, BPF_MAP_TYPE_HASH); __uint(max_entries, 4096);
    __type(key, struct ambit_mb_connection_key); __type(value, __u64);
} ambit_mb_conns SEC(".maps");
struct {
    __uint(type, BPF_MAP_TYPE_HASH); __uint(max_entries, 4096);
    __type(key, struct ambit_mb_call_key); __type(value, struct ambit_mb_call_state);
} ambit_mb_calls SEC(".maps");
struct {
    __uint(type, BPF_MAP_TYPE_HASH); __uint(max_entries, 4096);
    __type(key, struct ambit_mb_connection_key); __type(value, __u64);
} ambit_mb_reqs SEC(".maps");

/* These user-space layouts are restricted to the pinned Slurm build, not CO-RE. */
struct slurm_buffer { __u32 magic, padding; __u64 head; __u32 size, processed; };

static __always_inline struct ambit_boundary_counts *scope_counts(void)
{
    __u32 zero = 0;
    __u64 id = bpf_get_current_pid_tgid();
    struct ambit_boundary_config *cfg = bpf_map_lookup_elem(&ambit_mb_cfg, &zero);
    struct ambit_boundary_counts *n = bpf_map_lookup_elem(&ambit_mb_stats, &zero);
    if (!cfg || !cfg->enabled || !n || ((__u32)(id >> 32) != cfg->service_pid &&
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
    if (ambit_boundary_event_clear(e)) {
        __sync_fetch_and_add(&n->read_failures, 1);
        __sync_fetch_and_add(&n->lost, 1);
        bpf_ringbuf_discard(e, 0);
        return NULL;
    }
    e->sequence = seq; e->pid = id >> 32; e->tid = (__u32)id;
    e->monotonic_ns = bpf_ktime_get_ns();
    e->boot_ns = bpf_ktime_get_boot_ns();
    e->cgroup_id = bpf_get_current_cgroup_id();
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
        if (operation != AMBIT_MB_CREATE && operation != AMBIT_MB_OPEN) {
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
            if (operation == AMBIT_MB_OPEN) {
                e->result = pointer ? 0 : -1;
            } else if (operation == AMBIT_MB_CREATE) {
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

static __always_inline void decoded_request(struct ambit_boundary_event *e, __u64 pointer)
{
    __u16 type = 0, protocol = 0;
    __u64 data = 0;
    struct ambit_slurm_message_prefix *msg = (void *)pointer;
    if (bpf_probe_read_user(&type, sizeof(type), &msg->message_type) ||
        bpf_probe_read_user(&protocol, sizeof(protocol), &msg->protocol_version)) {
        e->error = 26; return;
    }
    e->request.valid = 1;
    e->request.message_type = type; e->request.protocol_version = protocol;
    /* Record unsupported versions/types without interpreting their payload. */
    if (protocol != (43U << 8)) return;
    if (type == 1008 || type == 4003 || type == 2049) { e->request.target_kind = 1; return; }
    if (type != 2021 && type != 5032 && type != 5005) return;
    if (bpf_probe_read_user(&data, sizeof(data), &msg->data_pointer) || !data) {
        e->error = 27; return;
    }
    if (type == 2021) {
        e->request.target_kind = 2;
        if (bpf_probe_read_user(&e->request.job_id, sizeof(e->request.job_id), (void *)data)) e->error = 28;
        return;
    }
    struct ambit_slurm_kill_prefix kill = {};
    if (bpf_probe_read_user(&kill, sizeof(kill), (void *)data)) { e->error = 29; return; }
    e->request.target_kind = kill.selector_pointer ? 3 : 4;
    e->request.signal = kill.signal; e->request.flags = kill.flags;
    e->request.job_id = kill.job_id; e->request.step_id = kill.step_id;
    e->request.het_component = kill.het_component;
    e->request.sluid = kill.sluid;
    if (kill.selector_pointer) {
        long length = bpf_probe_read_user_str(e->request.selector, AMBIT_SELECTOR_BYTES, (void *)kill.selector_pointer);
        if (length <= 0) { e->error = 30; return; }
        e->request.selector_length = (__u32)length - 1;
        e->request.selector_truncated = length == AMBIT_SELECTOR_BYTES;
    }
    if (kill.sibling_pointer) {
        long length = bpf_probe_read_user_str(e->request.sibling, AMBIT_SELECTOR_BYTES, (void *)kill.sibling_pointer);
        if (length <= 0) { e->error = 31; return; }
        e->request.sibling_length = (__u32)length - 1;
        e->request.sibling_truncated = length == AMBIT_SELECTOR_BYTES;
    }
}

static __always_inline int track_service(__u64 pointer, __u32 operation, __u32 phase,
                                         __s64 result, __u32 response_type, __u64 data)
{
    struct ambit_boundary_counts *n = scope_counts();
    if (!n) return 0;
    __u32 zero = 0;
    struct ambit_boundary_config *cfg = bpf_map_lookup_elem(&ambit_mb_cfg, &zero);
    if (!cfg || (__u32)(bpf_get_current_pid_tgid() >> 32) != cfg->service_pid) return 0;
    struct ambit_boundary_event *e = new_event(n);
    if (!e) return 0;
    e->kind = 3; e->operation = operation; e->phase = phase;
    struct ambit_mb_call_key key = {};
    event_call_key(&key, e, operation);
    if (phase == 1) {
        struct ambit_mb_call_state state = {};
        state.call_id = e->sequence;
        state.connection.pid = e->pid;
        state.connection.process_start = e->process_start_ns;
        state.connection.pointer = pointer;
        e->call_id = state.call_id;
        if (operation == AMBIT_MB_DECODE) {
            state.request_id = state.call_id;
            if (!pointer || bpf_map_update_elem(&ambit_mb_reqs, &state.connection, &state.request_id, BPF_NOEXIST))
                e->error = 20;
            else __sync_fetch_and_add(&n->active_requests, 1);
        } else {
            __u64 *rid = bpf_map_lookup_elem(&ambit_mb_reqs, &state.connection);
            if (rid) state.request_id = *rid;
        }
        e->request_id = state.request_id;
        if (operation == AMBIT_MB_RESPONSE) {
            state.response_type = response_type;
            if (response_type == 8001) {
                if (bpf_probe_read_user(&state.return_code, sizeof(state.return_code), (void *)data)) e->error = 21;
                else state.code_valid = 1;
            } else if (response_type == 4004) {
                __u32 fields[3] = {};
                if (bpf_probe_read_user(fields, sizeof(fields), (void *)data)) e->error = 32;
                else {
                    state.submission_valid = 1; state.submitted_job_id = fields[0];
                    state.submitted_step_id = fields[1]; state.submission_error = fields[2];
                }
            }
            e->response_type = state.response_type; e->code_valid = state.code_valid; e->return_code = state.return_code;
            e->submission_valid = state.submission_valid; e->submitted_job_id = state.submitted_job_id;
            e->submitted_step_id = state.submitted_step_id; e->submission_error = state.submission_error;
        }
        if (operation == AMBIT_MB_RELEASE) {
            /* Retire before free can recycle the address in another thread.
             * This means release-entry observed, not proof that free returned.
             */
            if (state.request_id) {
                if (bpf_map_delete_elem(&ambit_mb_reqs, &state.connection)) e->error = 22;
                else __sync_fetch_and_sub(&n->active_requests, 1);
            }
        } else {
            if (bpf_map_update_elem(&ambit_mb_calls, &key, &state, BPF_NOEXIST)) e->error = 23;
            else __sync_fetch_and_add(&n->pending_service_calls, 1);
        }
    } else {
        struct ambit_mb_call_state *stored = bpf_map_lookup_elem(&ambit_mb_calls, &key);
        if (!stored) e->error = 24;
        else {
            struct ambit_mb_call_state state = *stored;
            e->call_id = state.call_id; e->request_id = state.request_id;
            e->response_type = state.response_type; e->code_valid = state.code_valid; e->return_code = state.return_code;
            e->result = result;
            e->submission_valid = state.submission_valid; e->submitted_job_id = state.submitted_job_id;
            e->submitted_step_id = state.submitted_step_id; e->submission_error = state.submission_error;
            if (operation == AMBIT_MB_DECODE && result == 0) decoded_request(e, state.connection.pointer);
            if (bpf_map_delete_elem(&ambit_mb_calls, &key)) e->error = 25;
            else __sync_fetch_and_sub(&n->pending_service_calls, 1);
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
    key.operation = direction == 1 ? AMBIT_MB_RESPONSE : AMBIT_MB_DECODE;
    struct ambit_mb_call_state *service = bpf_map_lookup_elem(&ambit_mb_calls, &key);
    if (service) {
        e->service_call_id = service->call_id; e->request_id = service->request_id;
        e->response_type = service->response_type; e->code_valid = service->code_valid; e->return_code = service->return_code;
        e->submission_valid = service->submission_valid; e->submitted_job_id = service->submitted_job_id;
        e->submitted_step_id = service->submitted_step_id; e->submission_error = service->submission_error;
    }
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
{
    track_service(PT_REGS_PARM1(ctx), AMBIT_MB_DECODE, 1, 0, 0, 0);
    return capture(PT_REGS_PARM3(ctx), 2);
}

SEC("uretprobe/decode")
int boundary_decode_end(struct pt_regs *ctx)
{ return track_service(0, AMBIT_MB_DECODE, 2, (__s32)PT_REGS_RC(ctx), 0, 0); }
SEC("uprobe/response")
int boundary_response_begin(struct pt_regs *ctx)
{ return track_service(PT_REGS_PARM1(ctx), AMBIT_MB_RESPONSE, 1, 0, PT_REGS_PARM2(ctx), PT_REGS_PARM3(ctx)); }
SEC("uretprobe/response")
int boundary_response_end(struct pt_regs *ctx)
{ return track_service(0, AMBIT_MB_RESPONSE, 2, (__s32)PT_REGS_RC(ctx), 0, 0); }
SEC("uprobe/release")
int boundary_release(struct pt_regs *ctx)
{ return track_service(PT_REGS_PARM1(ctx), AMBIT_MB_RELEASE, 1, 0, 0, 0); }
SEC("uprobe/open")
int boundary_open_begin(struct pt_regs *ctx)
{ (void)ctx; return track_call(0, AMBIT_MB_OPEN, 1, 0); }
SEC("uretprobe/open")
int boundary_open_end(struct pt_regs *ctx)
{ return track_call(PT_REGS_RC(ctx), AMBIT_MB_OPEN, 2, 0); }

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
