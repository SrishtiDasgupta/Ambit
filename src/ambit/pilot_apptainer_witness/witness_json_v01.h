#ifndef AMBIT_APPTAINER_WITNESS_JSON_V01_H
#define AMBIT_APPTAINER_WITNESS_JSON_V01_H

#include <stddef.h>
#include <stdint.h>

int ambit_witness_ready_json_v01(
    const char *run_id,
    const char *nonce,
    uint64_t invocation_ordinal,
    const char *sif_sha256,
    const char *command_argv_sha256,
    char **payload,
    size_t *payload_size
);

int ambit_witness_validate_release_json_v01(
    const char *payload,
    size_t payload_size,
    const char *run_id,
    const char *nonce,
    uint64_t invocation_ordinal,
    const char *sif_sha256,
    const char *command_argv_sha256
);

#endif
