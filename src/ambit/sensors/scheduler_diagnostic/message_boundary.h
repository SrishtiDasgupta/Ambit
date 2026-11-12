#ifndef AMBIT_MESSAGE_BOUNDARY_H
#define AMBIT_MESSAGE_BOUNDARY_H

/* Experimental, exact-build x86-64 capture; not a production sensor ABI. */
#define AMBIT_FRAME_PART 16384U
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

/* Pinned non-DBD protocol: version/flags/type/body_length at 0/2/4/6.
 * The semantic claim is only that the typed data response was serialized.
 * Job/federation contents and authorization are not inferred from its type.
 */
static inline unsigned int ambit_boundary_wire_data_response(const struct ambit_boundary_event *event)
{
    const unsigned char *header = event->data[0];
    unsigned int version = ((unsigned int)header[0] << 8) | header[1];
    unsigned int type = ((unsigned int)header[4] << 8) | header[5];
    return event->direction == 1 && event->service_call_id && !event->error &&
           event->lengths[0] >= 10 && version == 11008U &&
           (type == 2004U || type == 2050U) && type == event->response_type &&
           event->lengths[2] > 0 && ambit_boundary_wire_u32(header + 6) == event->lengths[2];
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

/* Copy a zero-filled read-only map value, rather than unrolling tens of thousands
 * of stores or generating an unsupported BPF memset. Check helper failure before
 * emitting anything. The host implementation exercises the same zero-byte
 * contract, including padding, without needing a live BPF program.
 */
#ifdef AMBIT_BOUNDARY_BPF
static const struct ambit_boundary_event ambit_mb_zero_event = {0};
#endif
static inline __attribute__((always_inline))
int ambit_boundary_event_clear(struct ambit_boundary_event *event)
{
#ifdef AMBIT_BOUNDARY_BPF
    return (int)bpf_probe_read_kernel(event, sizeof(*event), &ambit_mb_zero_event);
#else
    volatile unsigned char *bytes = (volatile unsigned char *)event;
    for (unsigned int i = 0; i < sizeof(*event); i++)
        bytes[i] = 0;
    return 0;
#endif
}
#endif
