#ifndef AMBIT_GATE_WAIT_V01_H
#define AMBIT_GATE_WAIT_V01_H

#include <stddef.h>

int ambit_gate_wait_v01(
    const char *root,
    const char *filename,
    char **payload,
    size_t *payload_size
);

#endif
