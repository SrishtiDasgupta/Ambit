#ifndef AMBIT_PRODUCTION_GATE_JSON_V01_H
#define AMBIT_PRODUCTION_GATE_JSON_V01_H

#include "gate_identity_linux_v01.h"

#include <stddef.h>

int ambit_production_gate_ready_json_v01(
    const char *run_id,
    const char *nonce,
    const char *sif_sha256,
    char *const command_argv[],
    const char *gate_executable_sha256,
    const struct ambit_gate_identity_v01 *identity,
    char **payload,
    size_t *payload_size,
    char subject_sha256[65],
    char command_argv_sha256[65]
);

int ambit_production_gate_validate_release_json_v01(
    const char *payload,
    size_t payload_size,
    const char *run_id,
    const char *nonce,
    const char *sif_sha256,
    char *const command_argv[],
    const char *subject_sha256,
    const char *command_argv_sha256
);

#endif
