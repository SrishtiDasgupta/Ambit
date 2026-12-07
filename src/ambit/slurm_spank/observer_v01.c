#define _POSIX_C_SOURCE 200809L

#include <slurm/slurm.h>
#include <slurm/spank.h>

#include "observer_notice_v01.h"

#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/types.h>
#include <sys/un.h>
#include <time.h>
#include <unistd.h>

const char plugin_name[] = "ambit observation-only Slurm notices v0.1";
const char plugin_type[] = "spank";
const uint32_t plugin_version = SLURM_VERSION_NUMBER;

static char notice_socket[sizeof(((struct sockaddr_un *)0)->sun_path)];
static int configured;
static uint32_t observed_job;
static pid_t emitter_pid;
static uint64_t sequence;
static uint64_t locally_queued;
static uint64_t dropped_or_uncertain;

static void configure(int count, char **arguments)
{
    static const char prefix[] = "notice-socket=";
    static const char job_prefix[] = "observed-job=";
    const char *path;
    size_t length;
    configured = 0;
    observed_job = 0;
    if ((count != 1 && count != 2) || arguments == NULL || arguments[0] == NULL ||
        strncmp(arguments[0], prefix, sizeof(prefix) - 1) != 0)
        return;
    path = arguments[0] + sizeof(prefix) - 1;
    length = strnlen(path, sizeof(notice_socket));
    if (length < 2 || length >= sizeof(notice_socket) || path[0] != '/' ||
        strstr(path, "/../") != NULL || strstr(path, "/./") != NULL ||
        strstr(path, "//") != NULL)
        return;
    if (count == 2) {
        const char *job_text;
        uintmax_t value;
        if (arguments[1] == NULL ||
            strncmp(arguments[1], job_prefix, sizeof(job_prefix) - 1) != 0)
            return;
        job_text = arguments[1] + sizeof(job_prefix) - 1;
        /* Controller scopes disable the scheduler callbacks. */
        if (job_text[0] < '1' || job_text[0] > '9' ||
            strspn(job_text, "0123456789") != strlen(job_text) || strlen(job_text) > 10)
            return;
        value = strtoumax(job_text, NULL, 10);
        if (value > UINT32_MAX)
            return;
        observed_job = (uint32_t)value;
    }
    memcpy(notice_socket, path, length + 1);
    configured = 1;
}

static void emit_notice(spank_t sp, const char *action, int rank, int current_pid,
                        int include_argv, int allocation_end)
{
    uint32_t job_id;
    uint32_t step_id = 0;
    int local_id;
    int global_id;
    pid_t task_pid;
    int argc = 0;
    char **argv = NULL;
    char rank_fields[160];
    char step_text[32];
    char argv_json[50000];
    const char *argv_status = "not-requested";
    size_t offset = 1;
    size_t raw_bytes = 0;
    int index;
    int length;
    struct timespec now;
    uint64_t callback_ns;
    char payload[61440];
    const char *clock_kind;
    enum ambit_observer_notice_result result;

    if (!configured || spank_context() != (allocation_end ? S_CTX_JOB_SCRIPT : S_CTX_REMOTE))
        return;
    if (getpid() != emitter_pid) {
        emitter_pid = getpid();
        sequence = 0;
        locally_queued = 0;
        dropped_or_uncertain = 0;
    }
    if (spank_get_item(sp, S_JOB_ID, &job_id) != ESPANK_SUCCESS || job_id == 0)
        return;
    if (observed_job != 0 && job_id != observed_job)
        return;
    if (!allocation_end &&
        (spank_get_item(sp, S_JOB_STEPID, &step_id) != ESPANK_SUCCESS ||
         step_id > SLURM_MAX_NORMAL_STEP_ID))
        return;
    if (allocation_end)
        (void)snprintf(step_text, sizeof(step_text), "null");
    else
        (void)snprintf(step_text, sizeof(step_text), "%" PRIu32, step_id);
    if (rank) {
        if (spank_get_item(sp, S_TASK_ID, &local_id) != ESPANK_SUCCESS ||
            spank_get_item(sp, S_TASK_GLOBAL_ID, &global_id) != ESPANK_SUCCESS ||
            local_id < 0 || global_id < 0)
            return;
        if (current_pid)
            task_pid = getpid();
        else if (spank_get_item(sp, S_TASK_PID, &task_pid) != ESPANK_SUCCESS)
            return;
        if (task_pid < 1)
            return;
        length = snprintf(rank_fields, sizeof(rank_fields),
            "\"global_task_id\":%d,\"local_task_id\":%d,\"task_pid\":%ld",
            global_id, local_id, (long)task_pid);
        if (length < 0 || (size_t)length >= sizeof(rank_fields))
            return;
    } else {
        (void)snprintf(rank_fields, sizeof(rank_fields),
            "\"global_task_id\":null,\"local_task_id\":null,\"task_pid\":null");
    }
    argv_json[0] = '[';
    if (include_argv) {
        argv_status = "unavailable";
        if (spank_get_item(sp, S_JOB_ARGV, &argc, &argv) == ESPANK_SUCCESS &&
            argc >= 1 && argc <= 256 && argv != NULL) {
            argv_status = "complete";
            for (index = 0; index < argc; ++index) {
                size_t argument_length;
                size_t byte;
                static const char hex[] = "0123456789abcdef";
                if (argv[index] == NULL) {
                    argv_status = "unavailable";
                    break;
                }
                argument_length = strnlen(argv[index], 24576);
                if (argument_length >= 24576 || raw_bytes + argument_length + 1 > 24576 ||
                    offset + argument_length * 2 + 4 >= sizeof(argv_json)) {
                    argv_status = "over-limit";
                    break;
                }
                raw_bytes += argument_length + 1;
                if (index != 0)
                    argv_json[offset++] = ',';
                argv_json[offset++] = '"';
                for (byte = 0; byte < argument_length; ++byte) {
                    unsigned char value = (unsigned char)argv[index][byte];
                    argv_json[offset++] = hex[value >> 4];
                    argv_json[offset++] = hex[value & 15U];
                }
                argv_json[offset++] = '"';
            }
        } else if (argc > 256) {
            argv_status = "over-limit";
        }
        if (strcmp(argv_status, "complete") != 0)
            offset = 1; /* Explicitly unavailable, never an invented full argv. */
    }
    argv_json[offset++] = ']';
    argv_json[offset] = '\0';
#ifdef CLOCK_BOOTTIME
    clock_kind = "boottime";
    if (clock_gettime(CLOCK_BOOTTIME, &now) != 0)
        return;
#else
    clock_kind = "monotonic";
    if (clock_gettime(CLOCK_MONOTONIC, &now) != 0)
        return;
#endif
    callback_ns = (uint64_t)now.tv_sec * UINT64_C(1000000000) + (uint64_t)now.tv_nsec;
    if (sequence == UINT64_MAX)
        return;
    ++sequence;
    length = snprintf(payload, sizeof(payload),
        "{\"schema_version\":\"ambit.slurm-observer-notice/v0.1\","
        "\"action\":\"%s\",\"job_id\":%" PRIu32 ",\"step_id\":%s,%s,"
        "\"emitter_pid\":%ld,\"notice_sequence\":%" PRIu64 ","
        "\"callback_ns\":%" PRIu64 ",\"clock_kind\":\"%s\","
        "\"argv_status\":\"%s\",\"argv_hex\":%s,"
        "\"locally_queued_before\":%" PRIu64 ",\"dropped_or_uncertain_before\":%" PRIu64 "}\n",
        action, job_id, step_text, rank_fields, (long)emitter_pid, sequence,
        callback_ns, clock_kind, argv_status, argv_json, locally_queued, dropped_or_uncertain);
    if (length < 0 || (size_t)length >= sizeof(payload)) {
        ++dropped_or_uncertain;
        return;
    }
    result = ambit_observer_notice_send(notice_socket, payload, (size_t)length, NULL);
    if (result == AMBIT_OBSERVER_NOTICE_LOCALLY_QUEUED)
        ++locally_queued;
    else
        ++dropped_or_uncertain;
}

/* Every callback is observation-only. No helper/permission request, actor pause,
 * argv rewrite, selector requirement or observer-dependent Slurm failure. */
int slurm_spank_init(spank_t sp, int ac, char **av)
{
    (void)sp;
    emitter_pid = 0;
    configure(ac, av);
    return ESPANK_SUCCESS;
}

int slurm_spank_init_post_opt(spank_t sp, int ac, char **av)
{
    (void)ac; (void)av;
    emit_notice(sp, "step-open", 0, 0, 0, 0);
    return ESPANK_SUCCESS;
}

int slurm_spank_task_post_fork(spank_t sp, int ac, char **av)
{
    (void)ac; (void)av;
    emit_notice(sp, "rank-fork", 1, 0, 0, 0);
    return ESPANK_SUCCESS;
}

int slurm_spank_task_init_privileged(spank_t sp, int ac, char **av)
{
    (void)ac; (void)av;
    emit_notice(sp, "rank-entry", 1, 1, 1, 0);
    return ESPANK_SUCCESS;
}

int slurm_spank_exit(spank_t sp, int ac, char **av)
{
    (void)ac; (void)av;
    emit_notice(sp, "step-close", 0, 0, 0, 0);
    return ESPANK_SUCCESS;
}

int slurm_spank_job_epilog(spank_t sp, int ac, char **av)
{
    configure(ac, av);
    emit_notice(sp, "allocation-end", 0, 0, 0, 1);
    return ESPANK_SUCCESS;
}
