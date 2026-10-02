#ifndef AMBIT_PROCESS_LIFECYCLE_HEALTH_BUILDER_V01_H
#define AMBIT_PROCESS_LIFECYCLE_HEALTH_BUILDER_V01_H

#include "stream_writer_v01.h"

/* Counters owned by the user-space ring-buffer consumer and ABI decoder. */
struct ambit_process_collector_counters_v01 {
    ambit_u64 userspace_events_received;
    ambit_u64 abi_records_rejected;
};

enum ambit_process_health_build_status_v01 {
    AMBIT_PROCESS_HEALTH_BUILD_OK = 0,
    AMBIT_PROCESS_HEALTH_BUILD_NULL_ARGUMENT = 1,
    AMBIT_PROCESS_HEALTH_BUILD_STATE = 2,
    AMBIT_PROCESS_HEALTH_BUILD_COUNTERS = 3,
    AMBIT_PROCESS_HEALTH_BUILD_VALUE = 4
};

/*
 * Assemble one health record without writing it. Kernel counters come only
 * from the BPF map, collector counters from the ring consumer, and durable
 * write counters from the stream writer. The returned record borrows string
 * pointers from the writer and error_code arguments.
 */
enum ambit_process_health_build_status_v01 ambit_process_build_health_v01(
    const struct ambit_process_stream_writer_v01 *writer,
    enum ambit_process_health_status_v01 status,
    ambit_u64 boot_ns,
    const struct ambit_process_kernel_counters_v01 *kernel,
    const struct ambit_process_collector_counters_v01 *collector,
    const char *error_code,
    struct ambit_process_health_jsonl_v01 *health
);

#endif /* AMBIT_PROCESS_LIFECYCLE_HEALTH_BUILDER_V01_H */
