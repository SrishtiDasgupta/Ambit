#ifndef AMBIT_OBSERVER_NOTICE_V01_H
#define AMBIT_OBSERVER_NOTICE_V01_H

#include <stddef.h>

#define AMBIT_OBSERVER_NOTICE_MAX_BYTES_V01 ((size_t)61440)

/* Transport outcome only. Neither value establishes receiver authentication,
 * acceptance, durable evidence, full coverage, or a workload permission result. */
enum ambit_observer_notice_result {
    AMBIT_OBSERVER_NOTICE_LOCALLY_QUEUED = 0,
    AMBIT_OBSERVER_NOTICE_DROPPED_OR_UNCERTAIN = 1
};

/* One nonblocking local datagram attempt: no receive, acknowledgement, retry,
 * helper execution or workload control. The observer owns authentication and
 * parsing; the trusted caller owns the configured endpoint and encoded payload.
 * A failed/missing receiver must never be converted into Slurm job failure.
 * Diagnostic errno is optional and must not be exposed as an application errno.
 */
enum ambit_observer_notice_result ambit_observer_notice_send(
    const char *socket_path, const void *payload, size_t length,
    int *diagnostic_errno);

#endif
