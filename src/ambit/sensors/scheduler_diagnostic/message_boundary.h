#ifndef AMBIT_MESSAGE_BOUNDARY_H
#define AMBIT_MESSAGE_BOUNDARY_H

/* Experimental, exact-build x86-64 capture; not a production sensor ABI. */
#define AMBIT_FRAME_PART 1024U
#define AMBIT_FRAME_MAX (3U * AMBIT_FRAME_PART)
struct ambit_boundary_config { unsigned int service_pid; unsigned int client_uid; unsigned int enabled; };
struct ambit_boundary_counts {
    unsigned long long observed, emitted, lost, read_failures;
    unsigned long long tracking_failures, pending_calls, active_connections;
    unsigned long long pending_service_calls, active_requests;
};
enum ambit_boundary_operation { AMBIT_MB_CREATE = 1, AMBIT_MB_DESTROY = 2,
                                AMBIT_MB_SEND = 3, AMBIT_MB_RECEIVE = 4, AMBIT_MB_OPEN = 5,
                                AMBIT_MB_DECODE = 6, AMBIT_MB_RESPONSE = 7, AMBIT_MB_RELEASE = 8 };
#define AMBIT_SELECTOR_BYTES 64U
/* Exact pinned x86-64 Slurm 25.05.3 layout; offsets checked against DWARF.
 * Only selected decoded fields are copied, never credentials or batch scripts.
 */
struct ambit_slurm_message_prefix {
    unsigned char before_data[0xc0];
    unsigned long long data_pointer;
    unsigned char before_type[0x18];
    unsigned short message_type, protocol_version;
};
struct ambit_slurm_kill_prefix {
    unsigned long long selector_pointer;
    unsigned short signal, flags;
    unsigned int padding;
    unsigned long long sibling_pointer;
    unsigned long long sluid;
    unsigned int job_id, het_component, step_id;
};
struct ambit_request_metadata {
    unsigned long long sluid;
    unsigned int valid, message_type, protocol_version, target_kind;
    unsigned int job_id, step_id, het_component, signal, flags;
    unsigned int selector_length, sibling_length, selector_truncated, sibling_truncated;
    unsigned char selector[AMBIT_SELECTOR_BYTES], sibling[AMBIT_SELECTOR_BYTES];
};
struct ambit_boundary_event {
    unsigned long long sequence, monotonic_ns, process_start_ns, thread_start_ns;
    unsigned long long boot_ns, cgroup_id;
    unsigned long long connection_id, call_id;
    unsigned long long request_id, service_call_id;
    long long result;
    unsigned int pid, tid, direction, error;
    unsigned int kind, operation, phase; /* kind: frame=1/client=2/service=3; phase: begin=1/end=2 */
    unsigned int response_type, code_valid, return_code;
    unsigned int submission_valid, submitted_job_id, submitted_step_id, submission_error;
    struct ambit_request_metadata request;
    unsigned int lengths[3];
    unsigned char data[3][AMBIT_FRAME_PART];
};

static inline unsigned int ambit_boundary_wire_u32(const unsigned char *bytes)
{
    return ((unsigned int)bytes[0] << 24) | ((unsigned int)bytes[1] << 16) |
           ((unsigned int)bytes[2] << 8) | (unsigned int)bytes[3];
}

/* RESPONSE_SLURM_RC in the pinned Slurm build serializes exactly one pack32
 * value in the body. Other response types have no interpretation here.
 */
static inline unsigned int ambit_boundary_wire_code(const struct ambit_boundary_event *event)
{
    return ((unsigned int)event->data[2][0] << 24) | ((unsigned int)event->data[2][1] << 16) |
           ((unsigned int)event->data[2][2] << 8) | (unsigned int)event->data[2][3];
}

/* Independent spans avoid carrying a potentially underflowing remaining value
 * between unrolled iterations. Invalid totals/indices never produce a span.
 */
static inline __attribute__((always_inline))
unsigned long long ambit_boundary_chunk_length(unsigned long long total, unsigned int part)
{
    if (!total || total > AMBIT_FRAME_MAX || part >= 3U)
        return 0;
    unsigned long long offset = (unsigned long long)part * AMBIT_FRAME_PART;
    if (total <= offset)
        return 0;
    unsigned long long length = total - offset;
    return length > AMBIT_FRAME_PART ? AMBIT_FRAME_PART : length;
}

/* Volatile byte stores cannot be folded back into an unsupported BPF memset.
 * Byte access also covers structure padding without alignment/aliasing tricks.
 * The BPF translation unit fully unrolls this fixed-size, diagnostic-only clear.
 */
static inline __attribute__((always_inline))
void ambit_boundary_event_clear(struct ambit_boundary_event *event)
{
    volatile unsigned char *bytes = (volatile unsigned char *)event;
#ifdef AMBIT_BOUNDARY_BPF
#pragma unroll
#endif
    for (unsigned int i = 0; i < sizeof(*event); i++)
        bytes[i] = 0;
}
#endif
