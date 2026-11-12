#ifndef AMBIT_MESSAGE_BOUNDARY_H
#define AMBIT_MESSAGE_BOUNDARY_H

/* Experimental, exact-build x86-64 capture; not a production sensor ABI. */
#define AMBIT_FRAME_PART 1024U
#define AMBIT_FRAME_MAX (3U * AMBIT_FRAME_PART)
struct ambit_boundary_config { unsigned int service_pid; unsigned int client_uid; };
struct ambit_boundary_counts {
    unsigned long long observed, emitted, lost, read_failures;
    unsigned long long tracking_failures, pending_calls, active_connections;
};
enum ambit_boundary_operation { AMBIT_MB_CREATE = 1, AMBIT_MB_DESTROY = 2,
                                AMBIT_MB_SEND = 3, AMBIT_MB_RECEIVE = 4 };
struct ambit_boundary_event {
    unsigned long long sequence, monotonic_ns, process_start_ns, thread_start_ns;
    unsigned long long connection_id, call_id;
    long long result;
    unsigned int pid, tid, direction, error;
    unsigned int kind, operation, phase; /* kind: frame=1/call=2; phase: begin=1/end=2 */
    unsigned int lengths[3];
    unsigned char data[3][AMBIT_FRAME_PART];
};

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
