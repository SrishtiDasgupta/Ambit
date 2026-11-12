/* Compile the real BPF initializer in isolation; no Linux headers required. */
#define AMBIT_BOUNDARY_BPF 1
extern long bpf_probe_read_kernel(void *destination, unsigned int size, const void *source);
#include "message_boundary.h"

int check_boundary_clear(struct ambit_boundary_event *event)
{
    return ambit_boundary_event_clear(event);
}
