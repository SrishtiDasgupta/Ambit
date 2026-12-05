#define _POSIX_C_SOURCE 200809L

#include "collector_v01.h"
#include "linux_metadata_system_provider_v01.h"
#include "readiness_v01.h"
#include "../collector_record_output_v01.h"

#include <errno.h>
#include <limits.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#define AMBIT_PROCESS_COLLECTOR_SENSOR_NAME \
    "ambit-process-lifecycle-sensor"
#define AMBIT_PROCESS_COLLECTOR_SENSOR_VERSION "0.1"
#define OPTION_BPF_OBJECT (1U << 0)
#define OPTION_CLUSTER (1U << 1)
#define OPTION_TARGET_CGROUP (1U << 2)
#define OPTION_SCOPE (1U << 3)
#define OPTION_RING_CAPACITY (1U << 4)
#define OPTION_OUTPUT_DIRECTORY (1U << 5)
#define OPTION_PARTIAL_NAME (1U << 6)
#define OPTION_FINAL_NAME (1U << 7)
#define OPTION_DRAIN_INTERVAL (1U << 8)
#define OPTION_READY_FD (1U << 9)
#define ALL_OPTIONS ((1U << 10) - 1U)

enum ambit_process_collector_exit_v01 {
    AMBIT_PROCESS_COLLECTOR_EXIT_CLEAN = 0,
    AMBIT_PROCESS_COLLECTOR_EXIT_USAGE = 2,
    AMBIT_PROCESS_COLLECTOR_EXIT_STARTUP = 3,
    AMBIT_PROCESS_COLLECTOR_EXIT_FAILED_TRACE = 4,
    AMBIT_PROCESS_COLLECTOR_EXIT_ABORTED_TRACE = 5
};

struct command_options_v01 {
    const char *bpf_object;
    const char *cluster;
    const char *target_cgroup;
    enum ambit_process_scope_match_v01 scope;
    ambit_u32 ring_capacity_bytes;
    ambit_u32 drain_interval_microseconds;
    int ready_fd;
    const char *output_directory;
    const char *partial_name;
    const char *final_name;
};

static volatile sig_atomic_t stop_requested;


static void usage(FILE *stream, const char *program)
{
    fprintf(
        stream,
        "usage: %s --bpf-object ABSOLUTE_PATH --cluster NAME "
        "--target-cgroup ABSOLUTE_PATH --scope exact|descendants "
        "--ring-capacity-bytes BYTES --drain-interval-us MICROSECONDS "
        "--ready-fd FD "
        "--output-directory ABSOLUTE_PATH "
        "--partial-name NAME --final-name NAME [--record-output-fd FD]\n",
        program
    );
}


static int canonical_absolute_path(const char *value)
{
    const char *component;
    const char *cursor;

    if (value == NULL || value[0] != '/' || value[1] == '\0')
        return 0;
    component = value + 1;
    for (cursor = component; ; ++cursor) {
        if (*cursor != '/' && *cursor != '\0')
            continue;
        if (
            cursor == component
            || (cursor - component == 1 && component[0] == '.')
            || (
                cursor - component == 2
                && component[0] == '.' && component[1] == '.'
            )
        )
            return 0;
        if (*cursor == '\0')
            return 1;
        component = cursor + 1;
    }
}


static int simple_name(const char *value)
{
    return value != NULL
        && value[0] != '\0'
        && strcmp(value, ".") != 0
        && strcmp(value, "..") != 0
        && strchr(value, '/') == NULL;
}


static int parse_capacity(const char *value, ambit_u32 *result)
{
    char *end = NULL;
    unsigned long parsed;

    if (
        value == NULL || value[0] == '\0'
        || value[0] == '+' || value[0] == '-'
    )
        return -1;
    errno = 0;
    parsed = strtoul(value, &end, 10);
    if (
        errno != 0 || end == value || *end != '\0'
        || parsed > UINT32_MAX || parsed < 4096U
        || (parsed & (parsed - 1U)) != 0U
    )
        return -1;
    *result = (ambit_u32)parsed;
    return 0;
}


static int parse_drain_interval(const char *value, ambit_u32 *result)
{
    char *end = NULL;
    unsigned long parsed;

    if (
        value == NULL || value[0] == '\0'
        || value[0] == '+' || value[0] == '-'
    )
        return -1;
    errno = 0;
    parsed = strtoul(value, &end, 10);
    if (
        errno != 0 || end == value || *end != '\0'
        || parsed < 1U || parsed > 1000000U
    )
        return -1;
    *result = (ambit_u32)parsed;
    return 0;
}


static int parse_ready_fd(const char *value, int *result)
{
    char *end = NULL;
    unsigned long parsed;

    if (
        value == NULL || value[0] == '\0'
        || value[0] == '+' || value[0] == '-'
    )
        return -1;
    errno = 0;
    parsed = strtoul(value, &end, 10);
    if (
        errno != 0 || end == value || *end != '\0'
        || parsed < 3U || parsed > (unsigned long)INT_MAX
    )
        return -1;
    *result = (int)parsed;
    return 0;
}


static int claim_option(unsigned int *seen, unsigned int option)
{
    if ((*seen & option) != 0U)
        return -1;
    *seen |= option;
    return 0;
}


static int parse_options(
    int argc,
    char **argv,
    struct command_options_v01 *options
)
{
    unsigned int seen = 0U;
    int index;

    memset(options, 0, sizeof(*options));
    if (argc < 2 || (argc - 1) % 2 != 0)
        return -1;
    for (index = 1; index < argc; index += 2) {
        const char *option = argv[index];
        const char *value = argv[index + 1];

        if (strcmp(option, "--bpf-object") == 0) {
            if (claim_option(&seen, OPTION_BPF_OBJECT) != 0)
                return -1;
            options->bpf_object = value;
        } else if (strcmp(option, "--cluster") == 0) {
            if (claim_option(&seen, OPTION_CLUSTER) != 0)
                return -1;
            options->cluster = value;
        } else if (strcmp(option, "--target-cgroup") == 0) {
            if (claim_option(&seen, OPTION_TARGET_CGROUP) != 0)
                return -1;
            options->target_cgroup = value;
        } else if (strcmp(option, "--scope") == 0) {
            if (claim_option(&seen, OPTION_SCOPE) != 0)
                return -1;
            if (strcmp(value, "exact") == 0)
                options->scope = AMBIT_PROCESS_SCOPE_EXACT;
            else if (strcmp(value, "descendants") == 0)
                options->scope =
                    AMBIT_PROCESS_SCOPE_TARGET_AND_DESCENDANTS;
            else
                return -1;
        } else if (strcmp(option, "--ring-capacity-bytes") == 0) {
            if (
                claim_option(&seen, OPTION_RING_CAPACITY) != 0
                || parse_capacity(value, &options->ring_capacity_bytes) != 0
            )
                return -1;
        } else if (strcmp(option, "--drain-interval-us") == 0) {
            if (
                claim_option(&seen, OPTION_DRAIN_INTERVAL) != 0
                || parse_drain_interval(
                    value, &options->drain_interval_microseconds
                ) != 0
            )
                return -1;
        } else if (strcmp(option, "--ready-fd") == 0) {
            if (
                claim_option(&seen, OPTION_READY_FD) != 0
                || parse_ready_fd(value, &options->ready_fd) != 0
            )
                return -1;
        } else if (strcmp(option, "--output-directory") == 0) {
            if (claim_option(&seen, OPTION_OUTPUT_DIRECTORY) != 0)
                return -1;
            options->output_directory = value;
        } else if (strcmp(option, "--partial-name") == 0) {
            if (claim_option(&seen, OPTION_PARTIAL_NAME) != 0)
                return -1;
            options->partial_name = value;
        } else if (strcmp(option, "--final-name") == 0) {
            if (claim_option(&seen, OPTION_FINAL_NAME) != 0)
                return -1;
            options->final_name = value;
        } else {
            return -1;
        }
    }
    if (
        seen != ALL_OPTIONS
        || options->cluster == NULL || options->cluster[0] == '\0'
        || !canonical_absolute_path(options->bpf_object)
        || !canonical_absolute_path(options->target_cgroup)
        || !canonical_absolute_path(options->output_directory)
        || !simple_name(options->partial_name)
        || !simple_name(options->final_name)
        || strcmp(options->partial_name, options->final_name) == 0
    )
        return -1;
    return 0;
}


static void request_stop(int signal_number)
{
    (void)signal_number;
    stop_requested = 1;
}


static int install_signal_handlers(void)
{
    struct sigaction action;

    memset(&action, 0, sizeof(action));
    action.sa_handler = request_stop;
    if (sigemptyset(&action.sa_mask) != 0)
        return -1;
    if (sigaction(SIGTERM, &action, NULL) != 0)
        return -1;
    if (sigaction(SIGINT, &action, NULL) != 0)
        return -1;
    action.sa_handler = SIG_IGN;
    if (sigaction(SIGPIPE, &action, NULL) != 0)
        return -1;
    return 0;
}


static int boot_clock(void *opaque, ambit_u64 *result)
{
    struct timespec sample;

    (void)opaque;
    if (
        result == NULL || clock_gettime(CLOCK_BOOTTIME, &sample) != 0
        || sample.tv_sec < 0 || sample.tv_nsec < 0
        || sample.tv_nsec >= 1000000000L
        || (ambit_u64)sample.tv_sec
            > (UINT64_MAX - (ambit_u64)sample.tv_nsec) / 1000000000U
    )
        return -1;
    *result = (ambit_u64)sample.tv_sec * 1000000000U
        + (ambit_u64)sample.tv_nsec;
    return 0;
}


static int result_exit_code(
    enum ambit_process_collector_status_v01 status,
    const struct ambit_process_collector_v01 *collector
)
{
    if (
        collector->phase == AMBIT_PROCESS_COLLECTOR_FINALIZED
        && status != AMBIT_PROCESS_COLLECTOR_OK
    )
        return AMBIT_PROCESS_COLLECTOR_EXIT_FAILED_TRACE;
    return AMBIT_PROCESS_COLLECTOR_EXIT_ABORTED_TRACE;
}


int main(int argc, char **argv)
{
    static const struct ambit_process_collector_runtime_ops_v01 runtime_ops = {
        .start = ambit_process_bpf_runtime_start_v01,
        .poll = ambit_process_bpf_runtime_poll_v01,
        .stop = ambit_process_bpf_runtime_stop_v01
    };
    struct timespec poll_interval;
    struct command_options_v01 options;
    struct ambit_process_linux_system_provider_v01 provider_state;
    struct ambit_process_metadata_provider_v01 provider;
    struct ambit_process_collector_config_v01 config;
    struct ambit_process_collector_v01 collector;
    enum ambit_process_collector_status_v01 status;
    int record_output_fd;

    if (ambit_record_output_option_v01(&argc, argv, &record_output_fd) != 0)
        return AMBIT_PROCESS_COLLECTOR_EXIT_USAGE;
    if (argc == 2 && strcmp(argv[1], "--help") == 0) {
        usage(stdout, argv[0]);
        return AMBIT_PROCESS_COLLECTOR_EXIT_CLEAN;
    }
    if (parse_options(argc, argv, &options) != 0) {
        usage(stderr, argv[0]);
        return AMBIT_PROCESS_COLLECTOR_EXIT_USAGE;
    }
    if (record_output_fd != 0) {
        int checked = ambit_record_output_pipe_v01(record_output_fd, options.ready_fd);
        if (checked < 0)
            return AMBIT_PROCESS_COLLECTOR_EXIT_USAGE;
        (void)close(checked);
    }
    poll_interval.tv_sec =
        (time_t)(options.drain_interval_microseconds / 1000000U);
    poll_interval.tv_nsec = (long)(
        options.drain_interval_microseconds % 1000000U
    ) * 1000L;
    if (
        install_signal_handlers() != 0
        || ambit_process_linux_system_provider_init_v01(
            &provider_state, &provider
        ) != AMBIT_PROCESS_LINUX_SYSTEM_PROVIDER_OK
    ) {
        fprintf(stderr, "ambit-process-collector: startup initialization failed\n");
        return AMBIT_PROCESS_COLLECTOR_EXIT_STARTUP;
    }

    memset(&config, 0, sizeof(config));
    config.metadata.cluster_name = options.cluster;
    config.metadata.sensor_name = AMBIT_PROCESS_COLLECTOR_SENSOR_NAME;
    config.metadata.sensor_version = AMBIT_PROCESS_COLLECTOR_SENSOR_VERSION;
    config.metadata.scope_type = AMBIT_PROCESS_SCOPE_CGROUP_V2;
    config.metadata.scope_match = options.scope;
    config.metadata.ring_buffer_capacity_bytes = options.ring_capacity_bytes;
    config.metadata.drain_interval_microseconds =
        options.drain_interval_microseconds;
    config.metadata.target_cgroup_path = options.target_cgroup;
    config.metadata_provider = &provider;
    config.metadata_context = &provider_state.metadata;
    config.bpf_object_path = options.bpf_object;
    config.output_directory = options.output_directory;
    config.partial_name = options.partial_name;
    config.final_name = options.final_name;
    config.record_output_fd = record_output_fd;
    config.runtime_ops = &runtime_ops;
    config.boot_clock = boot_clock;

    ambit_process_collector_init_v01(&collector);
    status = ambit_process_collector_start_v01(&config, &collector);
    if (status != AMBIT_PROCESS_COLLECTOR_OK) {
        fprintf(
            stderr,
            "ambit-process-collector: startup failed status=%d\n",
            (int)status
        );
        return AMBIT_PROCESS_COLLECTOR_EXIT_STARTUP;
    }
    if (
        ambit_process_announce_ready_v01(options.ready_fd)
            != AMBIT_PROCESS_READINESS_OK
    ) {
        fprintf(stderr, "ambit-process-collector: readiness announcement failed\n");
        status = ambit_process_collector_stop_v01(&collector);
        (void)status;
        return AMBIT_PROCESS_COLLECTOR_EXIT_ABORTED_TRACE;
    }

    while (!stop_requested) {
        status = ambit_process_collector_poll_v01(&collector, 0);
        if (status != AMBIT_PROCESS_COLLECTOR_OK) {
            fprintf(
                stderr,
                "ambit-process-collector: collection failed status=%d\n",
                (int)status
            );
            return result_exit_code(status, &collector);
        }
        if (!stop_requested) {
            struct timespec remaining = poll_interval;
#ifdef AMBIT_DELIVERY_BATCH_V01
            if (collector.writer.delivery.used) {
                int wait_ms = ambit_delivery_wait(&collector.writer.delivery, 100);
                long limit = (long)wait_ms * 1000000L;
                if (remaining.tv_sec || remaining.tv_nsec > limit) {
                    remaining.tv_sec = 0;
                    remaining.tv_nsec = limit;
                }
            }
#endif


            while (
                nanosleep(&remaining, &remaining) != 0
                && errno == EINTR && !stop_requested
            ) {
                /* Continue only the remaining portion of the fixed wait. */
            }
        }
    }

    status = ambit_process_collector_stop_v01(&collector);
    if (status == AMBIT_PROCESS_COLLECTOR_OK)
        return AMBIT_PROCESS_COLLECTOR_EXIT_CLEAN;
    if (collector.phase == AMBIT_PROCESS_COLLECTOR_FINALIZED) {
        fprintf(
            stderr,
            "ambit-process-collector: trace finalized incomplete status=%d\n",
            (int)status
        );
    } else {
        fprintf(
            stderr,
            "ambit-process-collector: shutdown failed status=%d\n",
            (int)status
        );
    }
    return result_exit_code(status, &collector);
}
