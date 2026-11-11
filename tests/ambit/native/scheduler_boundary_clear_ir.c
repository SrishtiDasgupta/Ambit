/* Compile the real BPF initializer in isolation; no Linux headers required. */
#define AMBIT_BOUNDARY_BPF 1
#include "message_boundary.h"

void check_boundary_clear(struct ambit_boundary_event *event)
{
    ambit_boundary_event_clear(event);
}
