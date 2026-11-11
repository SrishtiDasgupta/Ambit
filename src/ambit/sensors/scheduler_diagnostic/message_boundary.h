#ifndef AMBIT_MESSAGE_BOUNDARY_H
#define AMBIT_MESSAGE_BOUNDARY_H

/* Experimental, exact-build x86-64 capture; not a production sensor ABI. */
#define AMBIT_FRAME_PART 1024U
#define AMBIT_FRAME_MAX (3U * AMBIT_FRAME_PART)
struct ambit_boundary_config { unsigned int service_pid; unsigned int client_uid; };
struct ambit_boundary_counts {
    unsigned long long observed, emitted, lost, read_failures;
};
struct ambit_boundary_event {
    unsigned long long sequence, monotonic_ns, process_start_ns, thread_start_ns;
    unsigned int pid, tid, direction, error;
    unsigned int lengths[3];
    unsigned char data[3][AMBIT_FRAME_PART];
};
#endif
