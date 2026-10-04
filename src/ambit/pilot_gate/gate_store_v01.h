#ifndef AMBIT_GATE_STORE_V01_H
#define AMBIT_GATE_STORE_V01_H

#include <stddef.h>

int ambit_gate_publish_v01(
    const char *root,
    const char *filename,
    const char *payload,
    size_t payload_size
);

int ambit_gate_read_v01(
    const char *root,
    const char *filename,
    char **payload,
    size_t *payload_size
);

#endif
