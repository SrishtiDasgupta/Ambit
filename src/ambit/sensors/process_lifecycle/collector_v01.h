#ifndef AMBIT_PROCESS_LIFECYCLE_COLLECTOR_V01_H
#define AMBIT_PROCESS_LIFECYCLE_COLLECTOR_V01_H

#include "bpf_runtime_v01.h"
#include "health_builder_v01.h"
#include "metadata_v01.h"

typedef int (*ambit_process_collector_boot_clock_fn_v01)(
    void *opaque,
    ambit_u64 *boot_ns
);

struct ambit_process_collector_runtime_ops_v01 {
    enum ambit_process_bpf_runtime_status_v01 (*start)(
        const struct ambit_process_bpf_runtime_config_v01 *config,
        struct ambit_process_bpf_runtime_v01 *state
    );
    enum ambit_process_bpf_runtime_status_v01 (*poll)(
        struct ambit_process_bpf_runtime_v01 *state,
        int timeout_milliseconds
    );
    enum ambit_process_bpf_runtime_status_v01 (*stop)(
        struct ambit_process_bpf_runtime_v01 *state,
        struct ambit_process_bpf_runtime_result_v01 *result
    );
};

struct ambit_process_collector_config_v01 {
    struct ambit_process_metadata_config_v01 metadata;
    const struct ambit_process_metadata_provider_v01 *metadata_provider;
    void *metadata_context;
    const char *bpf_object_path;
    const char *output_directory;
    const char *partial_name;
    const char *final_name;
    /* Zero preserves legacy files; an inherited FD >2 selects pipe output. */
    int record_output_fd;
    const struct ambit_process_collector_runtime_ops_v01 *runtime_ops;
    ambit_process_collector_boot_clock_fn_v01 boot_clock;
    void *boot_clock_context;
};

enum ambit_process_collector_phase_v01 {
    AMBIT_PROCESS_COLLECTOR_INITIAL = 0,
    AMBIT_PROCESS_COLLECTOR_ACTIVE = 1,
    AMBIT_PROCESS_COLLECTOR_FINALIZED = 2,
    AMBIT_PROCESS_COLLECTOR_ABORTED = 3
};

enum ambit_process_collector_status_v01 {
    AMBIT_PROCESS_COLLECTOR_OK = 0,
    AMBIT_PROCESS_COLLECTOR_NULL_ARGUMENT = 1,
    AMBIT_PROCESS_COLLECTOR_CONFIGURATION = 2,
    AMBIT_PROCESS_COLLECTOR_STATE = 3,
    AMBIT_PROCESS_COLLECTOR_METADATA = 4,
    AMBIT_PROCESS_COLLECTOR_STREAM = 5,
    AMBIT_PROCESS_COLLECTOR_RUNTIME_START = 6,
    AMBIT_PROCESS_COLLECTOR_RUNTIME_POLL = 7,
    AMBIT_PROCESS_COLLECTOR_RUNTIME_STOP = 8,
    AMBIT_PROCESS_COLLECTOR_DECODE = 9,
    AMBIT_PROCESS_COLLECTOR_HEALTH = 10,
    AMBIT_PROCESS_COLLECTOR_COUNTERS = 11,
    AMBIT_PROCESS_COLLECTOR_CLOCK = 12,
    AMBIT_PROCESS_COLLECTOR_LOSS = 13
};

struct ambit_process_collector_v01 {
    enum ambit_process_collector_phase_v01 phase;
    struct ambit_process_acquired_context_v01 context;
    struct ambit_process_stream_writer_v01 writer;
    struct ambit_process_bpf_runtime_v01 runtime;
    struct ambit_process_collector_counters_v01 counters;
    const struct ambit_process_collector_runtime_ops_v01 *runtime_ops;
    ambit_process_collector_boot_clock_fn_v01 boot_clock;
    void *boot_clock_context;
    ambit_u64 next_sequence;
    enum ambit_process_collector_status_v01 callback_failure;
    int runtime_active;
};

void ambit_process_collector_init_v01(
    struct ambit_process_collector_v01 *collector
);

enum ambit_process_collector_status_v01 ambit_process_collector_start_v01(
    const struct ambit_process_collector_config_v01 *config,
    struct ambit_process_collector_v01 *collector
);

enum ambit_process_collector_status_v01 ambit_process_collector_poll_v01(
    struct ambit_process_collector_v01 *collector,
    int timeout_milliseconds
);

enum ambit_process_collector_status_v01 ambit_process_collector_stop_v01(
    struct ambit_process_collector_v01 *collector
);

#endif /* AMBIT_PROCESS_LIFECYCLE_COLLECTOR_V01_H */
