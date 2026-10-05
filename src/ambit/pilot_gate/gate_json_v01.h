#ifndef AMBIT_GATE_JSON_V01_H
#define AMBIT_GATE_JSON_V01_H

#include <stddef.h>

#include "gate_identity_linux_v01.h"

int ambit_gate_ready_json_v01(
    const char *mode,
    const char *run_id,
    const char *nonce,
    const struct ambit_gate_identity_v01 *identity,
    char **payload,
    size_t *payload_size
);

int ambit_gate_validate_release_json_v01(
    const char *payload,
    size_t payload_size,
    const char *mode,
    const char *run_id,
    const char *nonce,
    const struct ambit_gate_identity_v01 *identity,
    const char *sif_sha256,
    char *const command_argv[]
);

#endif
